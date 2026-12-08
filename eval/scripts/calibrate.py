#!/usr/bin/env python3
"""Engine calibration for Phase 3: node budget N, epsilon, stability, severity.

Uses the frozen dataset's S1 (and additional seed positions) against Stockfish 17.1.

  STOCKFISH_PATH=... services/chess-engine/.venv/bin/python eval/scripts/calibrate.py
"""
from __future__ import annotations

import json
import math
import os
import random
import statistics
import sys
import time
from pathlib import Path

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
sys.path.insert(0, str(EVAL / "scripts"))
from severity import (  # noqa: E402
    cp_white,
    expected_score_lichess_curve,
    expected_score_python_chess,
    gap_expected,
)

STOCKFISH = Path(os.environ.get(
    "STOCKFISH_PATH",
    str(ROOT / "services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon"),
))
CANDIDATE_NODES = [50_000, 150_000, 400_000, 1_000_000]
REF_NODES = 5_000_000
OUT = EVAL / "calibration" / "results"
SEED = 64


def load_s1(limit: int | None = None) -> list[dict]:
    cases = []
    for line in (EVAL / "dataset" / "cases.jsonl").read_text().splitlines():
        c = json.loads(line)
        if c["stratum"] == "S1":
            cases.append(c)
    cases.sort(key=lambda c: c["id"])
    return cases if limit is None else cases[:limit]


def board_of(case: dict) -> chess.Board:
    b = chess.Board(case["position"].get("start_fen", chess.STARTING_FEN))
    for m in case["position"].get("moves", []):
        b.push_uci(m)
    return b


def analyse(eng, board, nodes, multipv=2):
    t0 = time.perf_counter()
    infos = eng.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv, game=object())
    ms = (time.perf_counter() - t0) * 1000
    if not isinstance(infos, list):
        infos = [infos]
    lines = []
    for info in infos:
        pv = info.get("pv") or []
        if not pv:
            continue
        cp = cp_white(info["score"])
        lines.append({
            "uci": pv[0].uci(),
            "cp": cp,
            "expected": expected_score_lichess_curve(cp),
            "mate": info["score"].white().mate(),
            "pv": [m.uci() for m in pv[:6]],
            "depth": info.get("depth"),
            "nodes": info.get("nodes"),
        })
    return lines, ms


def run_s1_solve_rates(eng, cases: list[dict]) -> dict:
    rows = []
    for nodes in CANDIDATE_NODES + [REF_NODES]:
        hits = 0
        times = []
        for case in cases:
            board = board_of(case)
            lines, ms = analyse(eng, board, nodes, multipv=1)
            times.append(ms)
            ok = bool(lines) and lines[0]["uci"] == case["ground_truth"]["expected_uci"]
            hits += int(ok)
            rows.append({"case": case["id"], "nodes": nodes, "best": lines[0]["uci"] if lines else None,
                         "expected": case["ground_truth"]["expected_uci"], "ok": ok, "ms": ms})
        print(f"  nodes={nodes:>8} solve={hits}/{len(cases)} "
              f"mean={statistics.mean(times):.0f}ms p95={sorted(times)[max(0, int(0.95*len(times))-1)]:.0f}ms",
              flush=True)
    return {"per_search": rows}


def run_stability(eng, cases: list[dict], nodes: int, repeats: int = 5) -> dict:
    """Repeat the same node-limited search; report agreement."""
    out = []
    for case in cases[:20]:
        board = board_of(case)
        trials = []
        for _ in range(repeats):
            lines, ms = analyse(eng, board, nodes, multipv=1)
            trials.append({"best": lines[0]["uci"] if lines else None,
                           "cp": lines[0]["cp"] if lines else None,
                           "pv": lines[0]["pv"] if lines else None,
                           "nodes_reported": lines[0]["nodes"] if lines else None,
                           "ms": ms})
        bests = [t["best"] for t in trials]
        cps = [t["cp"] for t in trials if t["cp"] is not None]
        out.append({
            "case": case["id"],
            "best_agreement": bests.count(bests[0]) / len(bests) if bests else 0,
            "unique_bests": sorted(set(bests)),
            "cp_range": [min(cps), max(cps)] if cps else None,
            "pv_identical": len({tuple(t["pv"] or []) for t in trials}) == 1,
            "trials": trials,
        })
    agree = statistics.mean(r["best_agreement"] for r in out) if out else 0
    print(f"  stability@{nodes}: mean best-agreement={agree:.3f} over {len(out)} positions × {repeats}", flush=True)
    return {"nodes": nodes, "repeats": repeats, "mean_best_agreement": agree, "positions": out}


def run_epsilon(eng, cases: list[dict], n: int, ref: int) -> dict:
    """Ordering stability of top-2 gap at N vs reference."""
    samples = []
    for case in cases:
        board = board_of(case)
        # Also include a few non-tactic boards for quieter gaps: skip if not enough legal
        low, ms_n = analyse(eng, board, n, multipv=2)
        high, ms_r = analyse(eng, board, ref, multipv=2)
        if len(low) < 2 or len(high) < 2:
            continue
        gap_n = abs(gap_expected(low[0]["cp"], low[1]["cp"]))
        order_n = (low[0]["uci"], low[1]["uci"])
        order_r = (high[0]["uci"], high[1]["uci"])
        # ordering preserved if top move at N is still better or equal preference at ref among the pair
        top_n = low[0]["uci"]
        preserved = high[0]["uci"] == top_n
        samples.append({
            "case": case["id"],
            "gap_n_expected": gap_n,
            "gap_n_cp": abs(low[0]["cp"] - low[1]["cp"]),
            "order_n": order_n,
            "order_ref": order_r,
            "top_preserved": preserved,
            "ms_n": ms_n,
            "ms_ref": ms_r,
        })

    # Also mine additional quiet positions for gap curve density
    rng = random.Random(SEED)
    for i in range(40):
        board = chess.Board()
        for _ in range(rng.randint(6, 16)):
            legal = list(board.legal_moves)
            if not legal or board.is_game_over():
                break
            board.push(rng.choice(legal))
        if board.is_game_over():
            continue
        low, ms_n = analyse(eng, board, n, multipv=2)
        high, ms_r = analyse(eng, board, ref, multipv=2)
        if len(low) < 2 or len(high) < 2:
            continue
        gap_n = abs(gap_expected(low[0]["cp"], low[1]["cp"]))
        samples.append({
            "case": f"quiet_{i}",
            "gap_n_expected": gap_n,
            "gap_n_cp": abs(low[0]["cp"] - low[1]["cp"]),
            "order_n": (low[0]["uci"], low[1]["uci"]),
            "order_ref": (high[0]["uci"], high[1]["uci"]),
            "top_preserved": high[0]["uci"] == low[0]["uci"],
            "ms_n": ms_n,
            "ms_ref": ms_r,
        })

    thresholds = [0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.08, 0.10]
    curve = []
    for thr in thresholds:
        subset = [s for s in samples if s["gap_n_expected"] >= thr]
        if not subset:
            curve.append({"epsilon": thr, "n": 0, "preserve_rate": None})
            continue
        rate = sum(s["top_preserved"] for s in subset) / len(subset)
        curve.append({"epsilon": thr, "n": len(subset), "preserve_rate": round(rate, 4)})
        print(f"  ε≥{thr:.3f}: preserve={rate:.3f} (n={len(subset)})", flush=True)

    # choose smallest ε with preserve_rate >= 0.95 and n>=20 when possible
    chosen = None
    for row in curve:
        if row["n"] and row["n"] >= 15 and row["preserve_rate"] is not None and row["preserve_rate"] >= 0.95:
            chosen = row["epsilon"]
            break
    if chosen is None:
        # fall back to best available
        viable = [r for r in curve if r["preserve_rate"] is not None and r["n"] >= 10]
        chosen = max(viable, key=lambda r: r["preserve_rate"])["epsilon"] if viable else 0.03

    return {"n_nodes": n, "ref_nodes": ref, "curve": curve, "chosen_epsilon_expected": chosen,
            "samples": samples}


def run_severity_check() -> dict:
    rows = []
    for cp in [0, 10, 20, 50, 80, 100, 150, 200, 300, 500, 900, 1500]:
        curve = expected_score_lichess_curve(cp)
        wdl = expected_score_python_chess(cp)
        rows.append({
            "cp": cp,
            "web_lichess_curve": round(curve, 6),
            "python_chess_lichess_wdl": round(wdl, 6),
            "abs_diff": round(abs(curve - wdl), 6),
        })
    mate = {
        "mate_plus_1_curve": expected_score_lichess_curve(10_000),
        "mate_minus_1_curve": expected_score_lichess_curve(-10_000),
        "note": "Web app maps mate to 100/0 winChance; calibration uses ±10000 cp on the logistic.",
    }
    max_diff = max(r["abs_diff"] for r in rows)
    return {"rows": rows, "max_abs_diff": max_diff, "equivalent": max_diff < 0.002, "mate": mate}


def choose_n(solve: dict, cases_n: int) -> dict:
    """Pick smallest candidate with solve rate within 3pp of the reference, preferring latency."""
    by_nodes = {}
    for row in solve["per_search"]:
        by_nodes.setdefault(row["nodes"], []).append(row)
    summary = []
    for nodes in CANDIDATE_NODES + [REF_NODES]:
        rows = by_nodes[nodes]
        times = [r["ms"] for r in rows]
        summary.append({
            "nodes": nodes,
            "solve_rate": sum(r["ok"] for r in rows) / len(rows),
            "mean_ms": statistics.mean(times),
            "p95_ms": sorted(times)[max(0, int(0.95 * len(times)) - 1)],
        })
    ref_rate = next(s["solve_rate"] for s in summary if s["nodes"] == REF_NODES)
    chosen = None
    for s in summary:
        if s["nodes"] == REF_NODES:
            continue
        if s["solve_rate"] >= ref_rate - 0.03 and s["solve_rate"] >= 0.85:
            chosen = s["nodes"]
            break
    if chosen is None:
        # pick best solve among candidates
        chosen = max((s for s in summary if s["nodes"] != REF_NODES), key=lambda s: s["solve_rate"])["nodes"]
    return {"candidates": summary, "chosen_N": chosen, "ref_nodes": REF_NODES, "ref_solve_rate": ref_rate}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases = load_s1()
    print(f"S1 cases={len(cases)} stockfish={STOCKFISH}", flush=True)
    eng = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    eng.configure({"Threads": 1, "Hash": 128})
    try:
        print("=== S1 solve rates ===", flush=True)
        solve = run_s1_solve_rates(eng, cases)
        n_choice = choose_n(solve, len(cases))
        N = n_choice["chosen_N"]
        print(f"chosen N={N}", flush=True)

        print("=== stability ===", flush=True)
        stability = run_stability(eng, cases, N, repeats=5)

        print("=== epsilon ===", flush=True)
        eps = run_epsilon(eng, cases, N, REF_NODES)
        print(f"chosen epsilon={eps['chosen_epsilon_expected']}", flush=True)
    finally:
        eng.quit()

    print("=== severity transform ===", flush=True)
    severity = run_severity_check()
    print(f"max |curve - python-chess wdl| = {severity['max_abs_diff']} equivalent={severity['equivalent']}", flush=True)

    report = {
        "stockfish": "17.1",
        "threads": 1,
        "hash_mb": 128,
        "candidate_nodes": CANDIDATE_NODES,
        "reference_nodes": REF_NODES,
        "s1_count": len(cases),
        "node_budget": n_choice,
        "stability": {"summary": {k: stability[k] for k in ("nodes", "repeats", "mean_best_agreement")}},
        "epsilon": {
            "chosen_epsilon_expected": eps["chosen_epsilon_expected"],
            "curve": eps["curve"],
            "n_nodes": N,
            "ref_nodes": REF_NODES,
        },
        "severity": severity,
    }
    (OUT / "calibration_summary.json").write_text(json.dumps(report, indent=2) + "\n")
    (OUT / "s1_solve_details.json").write_text(json.dumps(solve, indent=2) + "\n")
    (OUT / "stability_details.json").write_text(json.dumps(stability, indent=2) + "\n")
    (OUT / "epsilon_details.json").write_text(json.dumps({
        "curve": eps["curve"], "chosen": eps["chosen_epsilon_expected"],
        "sample_count": len(eps["samples"]),
        "samples": eps["samples"],
    }, indent=2) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

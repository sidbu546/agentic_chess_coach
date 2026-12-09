#!/usr/bin/env python3
"""DEV-only review_move skill evaluation (Phase 4). Do not use held-out TEST."""
from __future__ import annotations

import json
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

import chess

REPO = Path(__file__).resolve().parents[2]
import sys

sys.path.insert(0, str(REPO / "services/chess-engine"))

from chess_service.config import resolve_stockfish_path
from chess_service.engine.pool import EnginePool
from chess_service.skills.review_move import review_move

OUT = REPO / "eval/baseline/results"
CASES = REPO / "eval/dataset/cases.jsonl"
SPLIT = REPO / "eval/dataset/split.json"


def load_dev_cases() -> list[dict]:
    split = json.loads(SPLIT.read_text())
    dev = set(split["dev"])
    rows = []
    for line in CASES.read_text().splitlines():
        c = json.loads(line)
        if c["id"] in dev:
            rows.append(c)
    return rows


def reviewed_uci(case: dict) -> str | None:
    gt = case.get("ground_truth") or {}
    stratum = case["stratum"]
    if stratum == "S1":
        return gt.get("contrast_uci")  # review the inferior contrast, not the puzzle solution
    if stratum == "S2":
        return gt.get("move_b_uci") or gt.get("move_a_uci")
    if stratum == "S3":
        return gt.get("played_uci")
    if stratum == "S4":
        # teammate cases: only when a single legal move to review is clear
        return gt.get("move_uci") or gt.get("played_uci") or gt.get("reviewed_uci")
    return None


def main() -> None:
    path = resolve_stockfish_path()
    if not path:
        raise SystemExit("Stockfish required")
    pool = EnginePool(path, size=1, threads=1, hash_mb=64, hard_timeout_s=45.0, cache_size=256)
    pool.start()

    cases = load_dev_cases()
    details = []
    verdict_by = defaultdict(Counter)
    mode_by = defaultdict(Counter)
    latencies = []
    search_counts = []
    cache_hits = 0
    search_total = 0
    s2_false_concrete = []
    s3_gradual = []
    s1_anchors = Counter()
    forcedness_c = Counter()

    for i, case in enumerate(cases, start=1):
        mv = reviewed_uci(case)
        if not mv:
            continue
        fen = case["position"].get("start_fen", chess.STARTING_FEN)
        board = chess.Board(fen)
        for u in case["position"].get("moves") or []:
            board.push_uci(u)
        if chess.Move.from_uci(mv) not in board.legal_moves:
            details.append({"id": case["id"], "stratum": case["stratum"], "error": "illegal_move", "move": mv})
            continue
        t0 = time.perf_counter()
        try:
            out = review_move(board, mv, pool)
        except Exception as exc:  # noqa: BLE001
            details.append({"id": case["id"], "stratum": case["stratum"], "error": str(exc), "move": mv})
            continue
        ms = (time.perf_counter() - t0) * 1000
        latencies.append(ms)
        n_search = len(out["searches"])
        search_counts.append(n_search)
        search_total += n_search
        cache_hits += sum(1 for s in out["searches"] if s.get("from_cache"))
        stratum = case["stratum"]
        verdict_by[stratum][out["verdict"]] += 1
        mode_by[stratum][out["explanation"]["mode"]] += 1
        forcedness_c[out["forcedness"]] += 1
        anc = out["explanation"]["anchor"]
        row = {
            "id": case["id"],
            "stratum": stratum,
            "move": mv,
            "verdict": out["verdict"],
            "mode": out["explanation"]["mode"],
            "anchor_kind": None if anc is None else anc["kind"],
            "gap": out["gap"]["expected_delta"],
            "forcedness": out["forcedness"],
            "n_searches": n_search,
            "ms": round(ms, 2),
            "best": out["best_move"]["uci"],
        }
        details.append(row)
        if stratum == "S2" and out["explanation"]["mode"] == "CONCRETE":
            s2_false_concrete.append(row)
        if stratum == "S3" and out["explanation"]["mode"] == "GRADUAL":
            s3_gradual.append(row["id"])
        if stratum == "S1":
            s1_anchors[out["explanation"]["mode"] if anc is None else anc["kind"]] += 1
        if i % 10 == 0:
            print(f"  {i}/{len(cases)} done", flush=True)

    pool.stop()
    lat_sorted = sorted(latencies)
    summary = {
        "split": "dev",
        "n_reviewed": len(latencies),
        "verdict_by_stratum": {k: dict(v) for k, v in sorted(verdict_by.items())},
        "mode_by_stratum": {k: dict(v) for k, v in sorted(mode_by.items())},
        "s2_false_concrete_count": len(s2_false_concrete),
        "s2_false_concrete_ids": [r["id"] for r in s2_false_concrete],
        "s3_n": sum(verdict_by["S3"].values()),
        "s3_gradual_count": len(s3_gradual),
        "s3_gradual_rate": (len(s3_gradual) / sum(verdict_by["S3"].values())) if verdict_by["S3"] else None,
        "s1_anchor_or_mode": dict(s1_anchors),
        "forcedness": dict(forcedness_c),
        "avg_searches": statistics.mean(search_counts) if search_counts else None,
        "latency_ms": {
            "p50": lat_sorted[len(lat_sorted) // 2] if lat_sorted else None,
            "p95": lat_sorted[int(len(lat_sorted) * 0.95)] if lat_sorted else None,
            "mean": statistics.mean(latencies) if latencies else None,
        },
        "cache": {"hits": cache_hits, "searches": search_total,
                  "hit_rate": (cache_hits / search_total) if search_total else None},
        "policy": {"nodes": 150_000, "epsilon": 0.015, "delta": 0.10},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "review_move_dev_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (OUT / "review_move_dev_details.json").write_text(json.dumps(details, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("wrote", OUT / "review_move_dev_summary.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Prepare / run System B on the frozen eval dataset.

Without the coach package or OPENAI_API_KEY this script:

- validates the dataset;
- optionally hits the live chess service for engine-only ceilings;
- writes a stub baseline result documenting what remains.

With coach + key (after Person 2 code is present):

  python eval/baseline/run_system_b.py --chess-url http://127.0.0.1:8064 --llm openai --split test

Do NOT pass --llm scripted and call that the official System B baseline.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
DATASET = EVAL / "dataset" / "cases.jsonl"
SPLIT = EVAL / "dataset" / "split.json"
OUT_DIR = EVAL / "baseline" / "results"


def load_cases(split: str | None) -> list[dict]:
    split_ids = None
    if split:
        data = json.loads(SPLIT.read_text())
        split_ids = set(data[split])
    cases = [json.loads(line) for line in DATASET.read_text().splitlines()]
    if split_ids is not None:
        cases = [c for c in cases if c["id"] in split_ids]
    return cases


def chess_health(url: str) -> dict:
    with urllib.request.urlopen(url.rstrip("/") + "/v1/health", timeout=10) as r:
        return json.loads(r.read())


def engine_s1_ceiling(url: str, cases: list[dict], depth: int = 16) -> dict:
    """Ask /v1/analyze for S1 best move; measures Stockfish+service ceiling, not the LLM."""
    s1 = [c for c in cases if c["stratum"] == "S1"]
    hits = 0
    rows = []
    for case in s1:
        body = json.dumps({
            "position": case["position"],
            "limits": {"depth": depth, "multipv": 1},
        }).encode()
        req = urllib.request.Request(
            url.rstrip("/") + "/v1/analyze", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=120) as r:
            resp = json.loads(r.read())
        ms = (time.perf_counter() - t0) * 1000
        cands = resp.get("analysis", {}).get("candidates") or []
        best = cands[0]["move"]["uci"] if cands else None
        ok = best == case["ground_truth"]["expected_uci"]
        hits += int(ok)
        rows.append({"id": case["id"], "best": best, "expected": case["ground_truth"]["expected_uci"],
                     "ok": ok, "ms": round(ms, 1)})
    return {"s1_total": len(s1), "s1_hits": hits, "s1_rate": hits / max(1, len(s1)),
            "depth": depth, "rows": rows}


def export_teammate_yaml(cases: list[dict], dest: Path) -> None:
    """Best-effort export of a subset of fields for the existing coach evaluation harness."""
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit("pyyaml required for --export-yaml") from exc
    out = []
    for c in cases:
        item = {
            "id": c["id"],
            "question": c["question"],
            "position": {
                "moves": c["position"].get("moves") or [],
            },
            "level": c.get("level") or "intermediate",
        }
        if c["position"].get("start_fen"):
            item["position"]["start_fen"] = c["position"]["start_fen"]
        if c.get("player_color"):
            item["player_color"] = c["player_color"]
        if c.get("depth"):
            item["depth"] = c["depth"]
        if c["stratum"] == "S1":
            item["checks"] = [{"mentions_any": [c["ground_truth"]["expected_san"]]}]
        elif c["stratum"] == "S4":
            item["checks"] = c["ground_truth"].get("checks") or []
            item["min_supported"] = c["ground_truth"].get("min_supported", 1)
        out.append(item)
    dest.write_text(yaml.safe_dump(out, sort_keys=False))
    print("wrote", dest, "n=", len(out))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chess-url", default=os.environ.get("CHESS_API_URL", "http://127.0.0.1:8064"))
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--export-yaml", type=Path, help="Write teammate-harness cases.yaml subset")
    ap.add_argument("--engine-ceiling", action="store_true", help="Run S1 via /v1/analyze only")
    ap.add_argument("--llm", choices=["openai"], default=None,
                    help="Official baseline requires openai; scripted is refused")
    args = ap.parse_args()

    split = None if args.split == "all" else args.split
    cases = load_cases(split)
    print(f"loaded {len(cases)} cases split={args.split} strata={dict(Counter(c['stratum'] for c in cases))}")

    if args.export_yaml:
        export_teammate_yaml(cases, args.export_yaml)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "system": "B",
        "split": args.split,
        "n_cases": len(cases),
        "strata": dict(Counter(c["stratum"] for c in cases)),
        "chess_url": args.chess_url,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
        "llm_requested": args.llm,
        "status": None,
    }

    try:
        health = chess_health(args.chess_url)
        result["chess_health"] = health
        print("chess health:", health)
    except Exception as exc:
        result["chess_health_error"] = str(exc)
        print("chess service not reachable:", exc)

    if args.engine_ceiling and result.get("chess_health"):
        ceiling = engine_s1_ceiling(args.chess_url, cases)
        result["engine_s1_ceiling"] = {k: ceiling[k] for k in ("s1_total", "s1_hits", "s1_rate", "depth")}
        (OUT_DIR / "engine_s1_ceiling.json").write_text(json.dumps(ceiling, indent=2) + "\n")
        print("S1 engine ceiling:", result["engine_s1_ceiling"])

    if args.llm == "openai":
        if not os.environ.get("OPENAI_API_KEY"):
            result["status"] = "blocked_missing_openai_key"
            print("OPENAI_API_KEY missing — refusing to run a fake baseline.")
        else:
            coach_root = ROOT / "services" / "coach"
            if not (coach_root / "coach" / "agent.py").exists():
                result["status"] = "blocked_coach_not_on_branch"
                print("Coach package not present on this branch. Merge/checkout Person 2 code, then re-run.")
            else:
                result["status"] = "ready_invoke_teammate_harness"
                print("Invoke: cd services/coach && python -m evaluation.run --llm openai "
                      f"--chess-url {args.chess_url} --yes")
                print("(Wire cases via --export-yaml into evaluation/cases.yaml or extend run.py.)")
    else:
        result["status"] = "harness_only_no_llm_run"
        print("No --llm openai: wrote harness status only (not an official baseline score).")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = OUT_DIR / f"system_b_status_{stamp}.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    # also refresh a stable pointer
    (OUT_DIR / "system_b_status_latest.json").write_text(json.dumps(result, indent=2) + "\n")
    print("wrote", path)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Operational probe for provisional N=150000 without changing coach behavior.

Times /v1/analyze at N nodes on DEV FENs to estimate queue cost if review_move
used node budgets. System B itself continues to use coach depth limits.

  python eval/baseline/ops_n150k_probe.py --chess-url http://127.0.0.1:8064
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "eval" / "dataset" / "cases.jsonl"
SPLIT = ROOT / "eval" / "dataset" / "split.json"
OUT = ROOT / "eval" / "baseline" / "system_b" / "metrics" / "n150k_ops_probe.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chess-url", default="http://127.0.0.1:8064")
    ap.add_argument("--nodes", type=int, default=150_000)
    ap.add_argument("--limit", type=int, default=40, help="How many DEV positions to sample")
    args = ap.parse_args()

    dev = set(json.loads(SPLIT.read_text())["dev"])
    cases = [json.loads(l) for l in DATASET.read_text().splitlines() if json.loads(l)["id"] in dev]
    # Stratified-ish: take in file order truncated.
    cases = cases[: args.limit]
    rows = []
    for c in cases:
        body = json.dumps({"position": c["position"], "limits": {"nodes": args.nodes, "multipv": 3}}).encode()
        req = urllib.request.Request(
            args.chess_url.rstrip("/") + "/v1/analyze",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=180) as r:
            resp = json.loads(r.read())
        wall = (time.perf_counter() - t0) * 1000
        a = resp.get("analysis") or {}
        rows.append(
            {
                "id": c["id"],
                "stratum": c["stratum"],
                "wall_ms": round(wall, 1),
                "engine_time_ms": a.get("time_ms"),
                "nodes": a.get("nodes"),
                "depth": a.get("depth"),
            }
        )
        print(f"{c['id']} {wall:.0f}ms nodes={a.get('nodes')}", flush=True)

    walls = [r["wall_ms"] for r in rows]
    walls_sorted = sorted(walls)
    summary = {
        "nodes": args.nodes,
        "n": len(rows),
        "wall_ms_mean": statistics.mean(walls),
        "wall_ms_p50": walls_sorted[len(walls_sorted) // 2],
        "wall_ms_p95": walls_sorted[min(len(walls_sorted) - 1, int(0.95 * (len(walls_sorted) - 1)))],
        "serialized_note": "Coach uses one chess client; searches are sequential per answer.",
        "rows": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()

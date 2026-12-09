#!/usr/bin/env python3
"""Paired automatic B vs C comparison for a frozen split."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
B_MET = ROOT / "eval" / "baseline" / "system_b" / "metrics"
C_MET = ROOT / "eval" / "baseline" / "system_c" / "metrics"
OUT = ROOT / "eval" / "baseline" / "system_c" / "metrics"


def rate(block: dict, key: str) -> float | None:
    if not block:
        return None
    return block.get(key)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    args = ap.parse_args()
    b = json.loads((B_MET / f"{args.split}_metrics.json").read_text())
    c = json.loads((C_MET / f"{args.split}_metrics.json").read_text())

    def delta(bv, cv):
        if bv is None or cv is None:
            return None
        return round(cv - bv, 6)

    report = {
        "split": args.split,
        "S1_refutation_recall": {"B": rate(b["S1"], "refutation_recall"), "C": rate(c["S1"], "refutation_recall"),
                                 "delta": delta(rate(b["S1"], "refutation_recall"), rate(c["S1"], "refutation_recall"))},
        "S2_invented_clear_superiority": {
            "B": rate(b["S2"], "invented_clear_superiority_rate"),
            "C": rate(c["S2"], "invented_clear_superiority_rate"),
            "delta": delta(rate(b["S2"], "invented_clear_superiority_rate"), rate(c["S2"], "invented_clear_superiority_rate")),
        },
        "S3_fabricates_tactic_keywords": {
            "B": rate(b["S3"], "fabricates_tactic_keyword_rate"),
            "C": rate(c["S3"], "fabricates_tactic_keyword_rate"),
            "delta": delta(rate(b["S3"], "fabricates_tactic_keyword_rate"), rate(c["S3"], "fabricates_tactic_keyword_rate")),
        },
        "S3_hedge_keywords": {
            "B": rate(b["S3"], "hedge_keyword_rate"),
            "C": rate(c["S3"], "hedge_keyword_rate"),
            "delta": delta(rate(b["S3"], "hedge_keyword_rate"), rate(c["S3"], "hedge_keyword_rate")),
        },
        "ops": {
            "B": b.get("ops"),
            "C": c.get("ops"),
        },
        "routing_C": c.get("routing", {}).get("counts"),
        "license_C": {k: v for k, v in (c.get("license_compliance") or {}).items() if k != "rows"},
        "note": (
            "S2/S3 automatic rates are keyword heuristics; for DEV prefer human annotations on B "
            "and a matching human pass on C when available."
        ),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{args.split}_b_vs_c.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print("wrote", path)


if __name__ == "__main__":
    main()

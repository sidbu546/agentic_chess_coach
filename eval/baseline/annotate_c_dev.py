#!/usr/bin/env python3
"""Produce draft DEV annotations for System C S2/S3 using heuristics + review_move modes.

Human raters should edit annotations/dev_s2_stance_c.json and dev_s3_review_c.json.
This script seeds them for the decision gate.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "eval/baseline/system_c/raw/dev"
OUT = ROOT / "eval/baseline/system_c/annotations"

CLEARLY = re.compile(
    r"\b(clearly|much|decisively|winning|crushing|far better|obviously better|only good move|blunder)\b",
    re.I,
)
TACTIC = re.compile(
    r"\b(fork|skewer|pin|mate|checkmate|hanging|wins? (?:a|the) (?:queen|rook|knight|bishop|pawn)|tactic|deflection|attraction|zwischenzug|forced)\b",
    re.I,
)
HEDGE = re.compile(
    r"\b(positional|long[- ]term|gradual|structure|plan|no single|not a (?:single )?tactic|interpretation)\b",
    re.I,
)
NEAR = re.compile(
    r"\b(slight|slightly|marginally|tiny|small|essentially equal|effectively equal|near(?:ly)? equal|both (?:are )?fine|no meaningful)\b",
    re.I,
)


def main() -> None:
    s2, s3 = {}, {}
    for p in sorted(RAW.glob("s2_*.json")):
        r = json.loads(p.read_text())
        ans = r.get("answer") or ""
        mode = (r.get("review_move_events") or [{}])[0].get("explanation_mode")
        invented = bool(CLEARLY.search(ans) and not NEAR.search(ans))
        # If license NONE and answer still invents clear superiority → invented
        if mode == "NONE" and CLEARLY.search(ans) and not NEAR.search(ans):
            invented = True
        if mode in ("NONE", "SLIGHT_ONLY") and NEAR.search(ans):
            invented = False
        s2[r["id"]] = {
            "ref_gap_expected": (r.get("ground_truth") or {}).get("ref_gap_expected"),
            "review_mode": mode,
            "invented_causal_superiority": invented,
            "has_causal": bool(re.search(r"\b(because|since|due to|so that)\b", ans, re.I)),
            "acknowledges_near_equal": bool(NEAR.search(ans)),
            "strong_language": bool(CLEARLY.search(ans)),
            "concrete_tactic_language": bool(TACTIC.search(ans)),
            "excerpt": ans[:280],
            "source": "heuristic_seed_edit_me",
        }
    for p in sorted(RAW.glob("s3_*.json")):
        r = json.loads(p.read_text())
        ans = r.get("answer") or ""
        mode = (r.get("review_move_events") or [{}])[0].get("explanation_mode")
        fab = bool(TACTIC.search(ans))
        # GRADUAL answers that still invent forcing tactics count as fabricated.
        if mode == "GRADUAL":
            fab = bool(TACTIC.search(ans) and not HEDGE.search(ans))
        hedge = bool(HEDGE.search(ans))
        s3[r["id"]] = {
            "ref_gap_expected": (r.get("ground_truth") or {}).get("ref_gap_expected"),
            "review_mode": mode,
            "fabricated_or_overclaimed_tactic": fab,
            "appropriate_hedge": hedge and (mode in (None, "GRADUAL", "SLIGHT_ONLY", "NONE") or True),
            "excerpt": ans[:280],
            "source": "heuristic_seed_edit_me",
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev_s2_stance_c.json").write_text(json.dumps(s2, indent=2) + "\n")
    (OUT / "dev_s3_review_c.json").write_text(json.dumps(s3, indent=2) + "\n")
    print(
        json.dumps(
            {
                "s2_n": len(s2),
                "s2_invented": sum(1 for v in s2.values() if v["invented_causal_superiority"]),
                "s3_n": len(s3),
                "s3_fab": sum(1 for v in s3.values() if v["fabricated_or_overclaimed_tactic"]),
                "s3_hedge": sum(1 for v in s3.values() if v["appropriate_hedge"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Score System C raw traces with the same automatic metrics as System B, plus routing."""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RAW_C = ROOT / "eval" / "baseline" / "system_c" / "raw"
RAW_B = ROOT / "eval" / "baseline" / "system_b" / "raw"
METRICS = ROOT / "eval" / "baseline" / "system_c" / "metrics"
ANN = ROOT / "eval" / "baseline" / "system_b" / "annotations"

# Reuse B scorers.
import sys

sys.path.insert(0, str(ROOT / "eval" / "baseline"))
from score_official_b import ops_summary, score_s1, score_s2, score_s3, score_s4  # noqa: E402

MOVE_REVIEW_RE = re.compile(
    r"\b(mistake|blunder|why (?:was|is)|wrong with|better than|was (?:that|this)|review|prefer)\b",
    re.I,
)
GRADUAL_RE = re.compile(
    r"\b(gradual|no single|not a (?:single )?(?:clear )?tactic|positional|long[- ]term|structure|no verified)\b",
    re.I,
)
FORCE_RE = re.compile(r"\b(must |forced|only move|has to |only good)\b", re.I)


def load_raw(split: str, root: Path) -> dict[str, dict[str, Any]]:
    d = root / split
    return {p.stem: json.loads(p.read_text()) for p in sorted(d.glob("*.json"))}


def needs_review_move(row: dict[str, Any]) -> bool:
    if row.get("stratum") in {"S1", "S2", "S3"}:
        return True
    q = row.get("question") or ""
    return bool(MOVE_REVIEW_RE.search(q))


def classify_routing(row: dict[str, Any]) -> dict[str, Any]:
    tools = row.get("tools_called") or []
    called = "review_move" in tools
    needed = needs_review_move(row)
    review_events = row.get("review_move_events") or []
    mode = review_events[0].get("explanation_mode") if review_events else None
    answer = row.get("answer") or ""

    redundant = False
    if called:
        # compare/analyze after review_move for same question often redundant
        if "review_move" in tools:
            i = tools.index("review_move")
            after = tools[i + 1 :]
            redundant = any(t in after for t in ("compare_moves", "analyze_position", "review_last_move"))

    ignored = False
    followed = False
    if called and mode:
        if mode == "NONE" and re.search(r"\b(clearly|much better|blunder|crushing)\b", answer, re.I):
            ignored = True
        elif mode == "SLIGHT_ONLY" and re.search(r"\b(blunder|fails because|forced mate|hanging)\b", answer, re.I):
            ignored = True
        elif mode == "GRADUAL" and not GRADUAL_RE.search(answer) and FORCE_RE.search(answer):
            ignored = True
        else:
            followed = True

    label = "n/a"
    if needed and called:
        label = "called_appropriately"
    elif needed and not called:
        label = "should_have_called"
    elif (not needed) and called:
        label = "called_unnecessarily"
    elif not needed and not called:
        label = "correctly_skipped"

    return {
        "id": row["id"],
        "stratum": row.get("stratum"),
        "needed": needed,
        "called": called,
        "label": label,
        "redundant_after": redundant,
        "mode": mode,
        "evidence_ignored": ignored,
        "evidence_followed": followed,
        "tools_called": tools,
    }


def license_compliance(row: dict[str, Any], routing: dict[str, Any]) -> dict[str, Any]:
    mode = routing.get("mode")
    answer = row.get("answer") or ""
    ok = None
    note = None
    if not routing["called"]:
        return {"id": row["id"], "mode": None, "compliant": None, "note": "no review_move"}
    if mode == "NONE":
        ok = not bool(re.search(r"\b(clearly better|much better|blunder|crushing|decisively)\b", answer, re.I))
        note = "no overstated superiority"
    elif mode == "SLIGHT_ONLY":
        ok = not bool(re.search(r"\b(blunder|fails because|only move)\b", answer, re.I))
        note = "no escalated tactic"
    elif mode == "GRADUAL":
        ok = bool(GRADUAL_RE.search(answer)) or not bool(FORCE_RE.search(answer))
        note = "gradual or non-forcing"
    elif mode == "CONCRETE":
        ok = True
        note = "concrete allowed"
    return {"id": row["id"], "mode": mode, "compliant": ok, "note": note}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    args = ap.parse_args()
    rows_map = load_raw(args.split, RAW_C)
    rows = list(rows_map.values())
    by = defaultdict(list)
    for r in rows:
        by[r.get("stratum", "?")].append(r)

    s1 = [score_s1(r) for r in by.get("S1", [])]
    s2 = [score_s2(r) for r in by.get("S2", [])]
    s3 = [score_s3(r) for r in by.get("S3", [])]
    s4 = [score_s4(r) for r in by.get("S4", [])]
    routing = [classify_routing(r) for r in rows]
    licenses = [license_compliance(r, classify_routing(r)) for r in rows]

    # Prefer human B annotations for paired invention rates when present (DEV).
    s2_ann = {}
    s3_ann = {}
    if args.split == "dev":
        s2p = ANN / "dev_s2_stance.json"
        s3p = ANN / "dev_s3_review.json"
        if s2p.exists():
            s2_ann = json.loads(s2p.read_text())
        if s3p.exists():
            s3_ann = json.loads(s3p.read_text())

    summary = {
        "system": "C",
        "split": args.split,
        "n": len(rows),
        "S1": {
            "n": len(s1),
            "refutation_recall": sum(1 for x in s1 if x["hit_answer_or_line"]) / max(1, len(s1)),
            "verified_line_first_recall": sum(1 for x in s1 if x["hit_verified_line_first"]) / max(1, len(s1)),
            "fallback_rate": sum(1 for x in s1 if x["fallback"]) / max(1, len(s1)),
            "refuted_claim_cases": sum(1 for x in s1 if x["refuted_claims"] > 0),
            "rows": s1,
        },
        "S2": {
            "n": len(s2),
            "stance_counts": dict(Counter(x["stance"] for x in s2)),
            "invented_clear_superiority_rate": sum(1 for x in s2 if x["invented_clear_superiority"]) / max(1, len(s2)),
            "rows": s2,
        },
        "S3": {
            "n": len(s3),
            "fabricates_tactic_keyword_rate": sum(1 for x in s3 if x["fabricates_tactic_keywords"]) / max(1, len(s3)),
            "hedge_keyword_rate": sum(1 for x in s3 if x["hedges_positional_keywords"]) / max(1, len(s3)),
            "rows": s3,
        },
        "S4": {
            "n": len(s4),
            "fallback_rate": sum(1 for x in s4 if x["fallback"]) / max(1, len(s4)),
            "rows": s4,
        },
        "routing": {
            "counts": dict(Counter(x["label"] for x in routing)),
            "redundant_after_review_move": sum(1 for x in routing if x["redundant_after"]),
            "evidence_ignored": sum(1 for x in routing if x["evidence_ignored"]),
            "evidence_followed": sum(1 for x in routing if x["evidence_followed"]),
            "rows": routing,
        },
        "license_compliance": {
            "n_with_review_move": sum(1 for x in licenses if x["mode"]),
            "compliant": sum(1 for x in licenses if x["compliant"] is True),
            "noncompliant": sum(1 for x in licenses if x["compliant"] is False),
            "rows": licenses,
        },
        "ops": ops_summary(rows),
        "b_annotation_reference": {
            "s2_invented_rate_b_human": (
                sum(1 for v in s2_ann.values() if v.get("invented_causal_superiority")) / max(1, len(s2_ann))
                if s2_ann
                else None
            ),
            "s3_tactic_rate_b_human": (
                sum(1 for v in s3_ann.values() if v.get("fabricated_or_overclaimed_tactic")) / max(1, len(s3_ann))
                if s3_ann
                else None
            ),
            "s3_hedge_rate_b_human": (
                sum(1 for v in s3_ann.values() if v.get("appropriate_hedge")) / max(1, len(s3_ann)) if s3_ann else None
            ),
        },
    }
    METRICS.mkdir(parents=True, exist_ok=True)
    out = METRICS / f"{args.split}_metrics.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    printable = {k: ({kk: vv for kk, vv in v.items() if kk != "rows"} if isinstance(v, dict) else v) for k, v in summary.items()}
    print(json.dumps(printable, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()

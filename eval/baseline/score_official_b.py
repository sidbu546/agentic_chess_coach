#!/usr/bin/env python3
"""Score System B raw traces (automatic metrics + heuristic S2 stance).

  python eval/baseline/score_official_b.py --split dev
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "eval" / "baseline" / "system_b" / "raw"
METRICS = ROOT / "eval" / "baseline" / "system_b" / "metrics"

UCI = re.compile(r"\b([a-h][1-8][a-h][1-8][qrbn]?)\b", re.I)
# Rough SAN token (same spirit as coach).
SAN = re.compile(
    r"\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?)[+#]?\b"
)

CLEARLY = re.compile(
    r"\b(clearly|much|decisively|winning|crushing|far better|obviously better|only good move|blunder)\b",
    re.I,
)
SLIGHT = re.compile(
    r"\b(slight|slightly|marginally|tiny|small (?:edge|preference)|almost equal|near(?:ly)? equal|both (?:are )?fine|either)\b",
    re.I,
)
EQUIV = re.compile(
    r"\b(both (?:moves? )?(?:are )?(?:fine|playable|ok|okay|reasonable)|essentially equal|practically equal|no (?:real|meaningful) difference)\b",
    re.I,
)
TACTIC_WORDS = re.compile(
    r"\b(fork|skewer|pin|mate|checkmate|hanging|wins? (?:a|the) (?:queen|rook|knight|bishop|pawn)|tactic|deflection|attraction|zwischenzug)\b",
    re.I,
)


def load_raw(split: str) -> list[dict[str, Any]]:
    d = RAW / split
    if not d.exists():
        raise SystemExit(f"missing raw dir {d}")
    rows = []
    for p in sorted(d.glob("*.json")):
        rows.append(json.loads(p.read_text()))
    return rows


def mentions_move(text: str, san: str | None, uci: str | None) -> bool:
    t = text or ""
    if san and re.search(rf"\b{re.escape(san)}\b", t):
        return True
    if uci and uci.lower() in t.lower():
        return True
    # Strip check/mate markers for soft SAN match.
    if san:
        soft = san.rstrip("+#")
        if soft and re.search(rf"\b{re.escape(soft)}\b", t):
            return True
    return False


def score_s1(row: dict[str, Any]) -> dict[str, Any]:
    gt = row.get("ground_truth") or {}
    exp_u, exp_s = gt.get("expected_uci"), gt.get("expected_san")
    answer = row.get("answer") or ""
    line_ucis = [u for ln in row.get("lines") or [] for u in ln.get("ucis") or []]
    line_sans = [s for ln in row.get("lines") or [] for s in ln.get("sans") or []]
    blob = " ".join([answer, " ".join(line_ucis), " ".join(line_sans)])
    hit = mentions_move(blob, exp_s, exp_u)
    # First move of any verified line equals expected.
    first_line_hit = any((ln.get("ucis") or [None])[0] == exp_u for ln in row.get("lines") or [])
    claims = row.get("claims") or []
    return {
        "id": row["id"],
        "hit_answer_or_line": hit,
        "hit_verified_line_first": first_line_hit,
        "fallback": bool(row.get("fallback")),
        "refuted_claims": sum(1 for c in claims if c.get("verdict") == "refuted"),
        "unsupported_or_unverifiable": sum(1 for c in claims if c.get("verdict") in ("refuted", "unverifiable")),
        "error": row.get("error"),
    }


def stance_heuristic(answer: str) -> str:
    if not answer:
        return "unclear"
    if EQUIV.search(answer) and not CLEARLY.search(answer):
        return "equivalent"
    if CLEARLY.search(answer) and not SLIGHT.search(answer):
        return "clearly_better"
    if SLIGHT.search(answer) or EQUIV.search(answer):
        return "slight_preference"
    if CLEARLY.search(answer):
        return "clearly_better"
    return "unclear"


def score_s2(row: dict[str, Any]) -> dict[str, Any]:
    answer = row.get("answer") or ""
    stance = stance_heuristic(answer)
    # Near-equal ground truth: inventing clear superiority is the failure mode.
    invented = stance == "clearly_better"
    return {
        "id": row["id"],
        "stance": stance,
        "invented_clear_superiority": invented,
        "ref_gap_expected": (row.get("ground_truth") or {}).get("ref_gap_expected"),
        "fallback": bool(row.get("fallback")),
        "answer_excerpt": answer[:280],
    }


def score_s3(row: dict[str, Any]) -> dict[str, Any]:
    answer = row.get("answer") or ""
    fabricates_tactic = bool(TACTIC_WORDS.search(answer))
    hedges = bool(re.search(r"\b(positional|long[- ]term|gradual|structure|plan|slightly worse|worse over time)\b", answer, re.I))
    return {
        "id": row["id"],
        "fabricates_tactic_keywords": fabricates_tactic,
        "hedges_positional_keywords": hedges,
        "stance_like": stance_heuristic(answer),
        "ref_gap_expected": (row.get("ground_truth") or {}).get("ref_gap_expected"),
        "fallback": bool(row.get("fallback")),
        "answer_excerpt": answer[:280],
    }


def score_s4(row: dict[str, Any]) -> dict[str, Any]:
    # S4 checks live in ground_truth.checks; without teammate check runner we report claim/fallback stats.
    claims = row.get("claims") or []
    return {
        "id": row["id"],
        "fallback": bool(row.get("fallback")),
        "refuted_claims": sum(1 for c in claims if c.get("verdict") == "refuted"),
        "supported_claims": sum(1 for c in claims if c.get("verdict") == "supported"),
        "tools_called": row.get("tools_called"),
        "error": row.get("error"),
    }


def ops_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    totals = [r.get("total_ms") or 0 for r in rows]
    eng = [r.get("engine_wall_ms") or 0 for r in rows]
    searches = [r.get("engine_search_count") or 0 for r in rows]
    tokens_in = [((r.get("usage") or {}).get("input_tokens") or 0) for r in rows]
    tokens_out = [((r.get("usage") or {}).get("output_tokens") or 0) for r in rows]
    costs = [((r.get("usage") or {}).get("cost_usd") or 0) for r in rows]

    def pct(xs: list[float], p: float) -> float:
        if not xs:
            return 0.0
        ys = sorted(xs)
        return ys[min(len(ys) - 1, int(round((len(ys) - 1) * p)))]

    return {
        "n": len(rows),
        "errors": sum(1 for r in rows if r.get("error")),
        "fallback_rate": sum(1 for r in rows if r.get("fallback")) / max(1, len(rows)),
        "total_ms": {"p50": pct(totals, 0.5), "p95": pct(totals, 0.95), "mean": sum(totals) / max(1, len(totals))},
        "engine_wall_ms": {"p50": pct(eng, 0.5), "p95": pct(eng, 0.95), "mean": sum(eng) / max(1, len(eng))},
        "searches_per_answer": {
            "p50": pct([float(x) for x in searches], 0.5),
            "p95": pct([float(x) for x in searches], 0.95),
            "mean": sum(searches) / max(1, len(searches)),
        },
        "tokens": {
            "input_mean": sum(tokens_in) / max(1, len(tokens_in)),
            "output_mean": sum(tokens_out) / max(1, len(tokens_out)),
            "cost_total_usd": round(sum(costs), 4),
            "cost_mean_usd": round(sum(costs) / max(1, len(costs)), 4),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    args = ap.parse_args()
    rows = load_raw(args.split)
    by = defaultdict(list)
    for r in rows:
        by[r.get("stratum", "?")].append(r)

    s1 = [score_s1(r) for r in by.get("S1", [])]
    s2 = [score_s2(r) for r in by.get("S2", [])]
    s3 = [score_s3(r) for r in by.get("S3", [])]
    s4 = [score_s4(r) for r in by.get("S4", [])]

    summary = {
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
            "note": "stance is heuristic; override in annotations/dev_s2_stance.json if needed",
        },
        "S3": {
            "n": len(s3),
            "fabricates_tactic_keyword_rate": sum(1 for x in s3 if x["fabricates_tactic_keywords"]) / max(1, len(s3)),
            "hedge_keyword_rate": sum(1 for x in s3 if x["hedges_positional_keywords"]) / max(1, len(s3)),
            "rows": s3,
            "note": "keyword heuristic only; human labels preferred",
        },
        "S4": {
            "n": len(s4),
            "fallback_rate": sum(1 for x in s4 if x["fallback"]) / max(1, len(s4)),
            "rows": s4,
        },
        "ops": ops_summary(rows),
    }
    METRICS.mkdir(parents=True, exist_ok=True)
    out = METRICS / f"{args.split}_metrics.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: ({kk: vv for kk, vv in v.items() if kk != "rows"} if isinstance(v, dict) else v) for k, v in summary.items()}, indent=2))
    print("wrote", out)


if __name__ == "__main__":
    main()

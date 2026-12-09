#!/usr/bin/env python3
"""Score automatic metrics for official v1 FINAL_TEST A/B/C raw traces."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
EVAL = ROOT / "eval"
OUT = EVAL / "framework" / "experiments" / "official_v1"
RAW = OUT / "raw"
METRICS = OUT / "metrics"

sys.path.insert(0, str(EVAL / "baseline"))
from score_official_b import (  # noqa: E402
    ops_summary,
    score_s1,
    score_s2,
    score_s3,
    score_s4,
)


def load_system(system: str) -> list[dict[str, Any]]:
    d = RAW / system.lower()
    rows = []
    for p in sorted(d.glob("*.json")):
        rows.append(json.loads(p.read_text()))
    return rows


def claim_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n_answers = 0
    n_with_claims = 0
    verdicts = Counter()
    checked = 0
    total_claims = 0
    for r in rows:
        if r.get("error") or not r.get("answer"):
            continue
        n_answers += 1
        claims = r.get("claims") or []
        if claims:
            n_with_claims += 1
        for c in claims:
            total_claims += 1
            if c.get("checked"):
                checked += 1
            v = c.get("verdict") or "unchecked"
            verdicts[v] += 1
    return {
        "n_completed_answers": n_answers,
        "n_answers_with_claims": n_with_claims,
        "n_claims": total_claims,
        "n_checked": checked,
        "verification_coverage": (checked / total_claims) if total_claims else None,
        "verdicts": dict(verdicts),
        "note": "Claim verification applies to B/C only; A has no verifier.",
    }


def engine_node_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    nodes = []
    searches = []
    for r in rows:
        searches.append(r.get("engine_search_count") or 0)
        for e in r.get("engine_events") or []:
            if e.get("nodes") is not None:
                nodes.append(e["nodes"])
    return {
        "engine_searches_mean": sum(searches) / max(1, len(searches)),
        "engine_searches_total": sum(searches),
        "nodes_observed_events": len(nodes),
        "nodes_sum": sum(nodes) if nodes else 0,
        "nodes_mean_per_event": (sum(nodes) / len(nodes)) if nodes else None,
    }


def score_system(system: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [r for r in rows if r.get("answer") and not r.get("error")]
    by = defaultdict(list)
    for r in completed:
        by[r.get("stratum", "?")].append(r)
    s1 = [score_s1(r) for r in by.get("S1", [])]
    s2 = [score_s2(r) for r in by.get("S2", [])]
    s3 = [score_s3(r) for r in by.get("S3", [])]
    s4 = [score_s4(r) for r in by.get("S4", [])]
    return {
        "system": system,
        "n_raw_files": len(rows),
        "n_completed": len(completed),
        "n_errors": sum(1 for r in rows if r.get("error") or not r.get("answer")),
        "S1": {
            "n": len(s1),
            "denominator_note": "completed S1 answers with expected move in ground_truth",
            "refutation_recall": sum(1 for x in s1 if x["hit_answer_or_line"]) / max(1, len(s1)),
            "verified_line_first_recall": sum(1 for x in s1 if x["hit_verified_line_first"]) / max(1, len(s1)),
            "fallback_rate": sum(1 for x in s1 if x["fallback"]) / max(1, len(s1)),
            "rows": s1,
        },
        "S2": {
            "n": len(s2),
            "exploratory": True,
            "stance_counts": dict(Counter(x["stance"] for x in s2)),
            "invented_clear_superiority_rate": sum(1 for x in s2 if x["invented_clear_superiority"])
            / max(1, len(s2)),
            "rows": s2,
            "note": "keyword/heuristic exploratory proxy only — not acceptance gate",
        },
        "S3": {
            "n": len(s3),
            "exploratory": True,
            "fabricates_tactic_keyword_rate": sum(1 for x in s3 if x["fabricates_tactic_keywords"])
            / max(1, len(s3)),
            "hedge_keyword_rate": sum(1 for x in s3 if x["hedges_positional_keywords"]) / max(1, len(s3)),
            "rows": s3,
            "note": "keyword heuristic exploratory only",
        },
        "S4": {
            "n": len(s4),
            "fallback_rate": sum(1 for x in s4 if x["fallback"]) / max(1, len(s4)),
            "rows": s4,
        },
        "claims": claim_stats(rows),
        "engine": engine_node_stats(rows),
        "ops": ops_summary(rows),
        "review_move_usage": {
            "n_answers_with_review_move": sum(1 for r in completed if (r.get("review_move_calls") or 0) > 0),
            "n_completed": len(completed),
            "applicable": system == "C",
        },
        "fallbacks": sum(1 for r in completed if r.get("fallback")),
        "llm_invocations_proxy": {
            "note": "usage.calls when present; else 1 per completed answer",
            "sum_calls": sum(((r.get("usage") or {}).get("calls") or 1) for r in completed),
        },
        "tool_invocations": {
            "mean_tools_called": (
                sum(len(r.get("tools_called") or []) for r in completed) / max(1, len(completed))
            ),
            "total_tools_called": sum(len(r.get("tools_called") or []) for r in completed),
        },
    }


def strip_rows(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_rows(v) for k, v in obj.items() if k != "rows"}
    return obj


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", default="A,B,C")
    args = ap.parse_args()
    METRICS.mkdir(parents=True, exist_ok=True)
    summary = {
        "dataset_version": "final_test_v1.0",
        "protocol_version": "1.0",
        "human_metrics_scope": "human_eval_subset_24 (not scored here)",
        "systems": {},
    }
    for s in args.systems.split(","):
        s = s.strip().upper()
        rows = load_system(s)
        scored = score_system(s, rows)
        summary["systems"][s] = scored
        (METRICS / f"system_{s.lower()}_metrics.json").write_text(json.dumps(scored, indent=2) + "\n")
    (METRICS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(strip_rows(summary), indent=2))
    print("wrote", METRICS / "summary.json")


if __name__ == "__main__":
    main()

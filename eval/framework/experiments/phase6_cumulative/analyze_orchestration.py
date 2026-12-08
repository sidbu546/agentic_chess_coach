#!/usr/bin/env python3
"""Lightweight System D orchestration overhead analysis (sealed until human ratings lock).

Does not modify production. Distinguishes legitimate multi-skill investigation from
likely unnecessary repetition. Keep separate from the blind rating UI.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in (json.loads(l) for l in (OUT / "cases.jsonl").read_text().splitlines() if l.strip())}
SKILLS = {
    "analyze_strategy",
    "analyze_threats",
    "analyze_tactics",
    "review_move",
    "consult_knowledge",
    "inspect_relationships",
    "analyze_position",
    "explore_line",
    "compare_moves",
}


def load(system: str) -> dict[str, dict]:
    rows = {}
    for p in (OUT / "raw" / system).glob("*.json"):
        if p.name.startswith("_"):
            continue
        rows[p.stem] = json.loads(p.read_text())
    return rows


def consecutive_repeats(tools: list[str]) -> list[tuple[str, int]]:
    out = []
    i = 0
    while i < len(tools):
        j = i + 1
        while j < len(tools) and tools[j] == tools[i]:
            j += 1
        if j - i >= 2 and tools[i] in SKILLS:
            out.append((tools[i], j - i))
        i = j
    return out


def main():
    c_rows, d_rows = load("C"), load("D")
    by_cat = defaultdict(lambda: {"C": [], "D": []})
    d_detail = []
    repeat_events = []
    multi_skill = []

    for cid, case in CASES.items():
        cat = case["category"]
        for system, rows in (("C", c_rows), ("D", d_rows)):
            r = rows[cid]
            by_cat[cat][system].append(
                {
                    "latency_s": r.get("latency_s"),
                    "llm_calls": (r.get("usage") or {}).get("llm_calls"),
                    "cost_repaired": r.get("cost_usd_repaired"),
                    "tools": r.get("tools_called") or [],
                }
            )
        d = d_rows[cid]
        tools = d.get("tools_called") or []
        counts = Counter(tools)
        reps = consecutive_repeats(tools)
        skill_set = {t for t in tools if t in ("analyze_strategy", "analyze_threats", "analyze_tactics", "review_move")}
        row = {
            "id": cid,
            "category": cat,
            "control": case.get("control"),
            "tools_called": tools,
            "tool_counts": dict(counts),
            "consecutive_skill_repeats": [{"tool": t, "n": n} for t, n in reps],
            "n_analyze_strategy": counts.get("analyze_strategy", 0),
            "n_review_move": counts.get("review_move", 0),
            "n_analyze_tactics": counts.get("analyze_tactics", 0),
            "n_analyze_threats": counts.get("analyze_threats", 0),
            "latency_s": d.get("latency_s"),
            "llm_calls": (d.get("usage") or {}).get("llm_calls"),
            "input_tokens": (d.get("usage") or {}).get("input_tokens"),
            "cost_usd_repaired": d.get("cost_usd_repaired"),
            "cross_skill_combo": sorted(skill_set),
        }
        # Heuristic flags — not automatic "redundant" verdicts
        flags = []
        if counts.get("analyze_strategy", 0) >= 4:
            flags.append("high_strategy_repeat_count")
        if any(n >= 3 for _, n in reps if _ == "analyze_strategy"):
            flags.append("consecutive_strategy_burst")
        if len(skill_set) >= 3:
            flags.append("multi_skill_investigation")
        if counts.get("explore_line", 0) >= 5:
            flags.append("many_explore_line_calls")
        row["overhead_flags"] = flags
        d_detail.append(row)
        for t, n in reps:
            repeat_events.append({"id": cid, "category": cat, "tool": t, "consecutive": n})
        if len(skill_set) >= 2:
            multi_skill.append({"id": cid, "skills": sorted(skill_set), "category": cat})

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 3) if xs else None

    cat_summary = {}
    for cat, sides in by_cat.items():
        cat_summary[cat] = {
            "C": {
                "mean_latency_s": mean([x["latency_s"] for x in sides["C"]]),
                "mean_llm_calls": mean([x["llm_calls"] for x in sides["C"]]),
                "sum_cost_repaired": round(sum(x["cost_repaired"] or 0 for x in sides["C"]), 6),
            },
            "D": {
                "mean_latency_s": mean([x["latency_s"] for x in sides["D"]]),
                "mean_llm_calls": mean([x["llm_calls"] for x in sides["D"]]),
                "sum_cost_repaired": round(sum(x["cost_repaired"] or 0 for x in sides["D"]), 6),
                "strategy_calls": sum(
                    Counter(x["tools"]).get("analyze_strategy", 0) for x in sides["D"]
                ),
            },
        }

    # Aggregate skill totals
    skill_totals = Counter()
    for r in d_detail:
        skill_totals.update(r["tools_called"])

    findings = {
        "schema": "phase6_cumulative_orchestration_analysis_v0",
        "visibility": "SEALED_UNTIL_HUMAN_RATINGS_LOCKED",
        "note": (
            "Repeated skill calls are not automatically redundant. Consecutive identical "
            "strategy bursts and ≥4 strategy calls on one case are flagged for post-eval review. "
            "Multi-skill use on threat/tactic/strategy questions can be legitimate."
        ),
        "accounting": {
            "cost_usd_repaired": "Aggregate sum across 24 answers; also available per-answer in raw JSON",
            "cost_usd_raw": "Production pricing often 0.0 under ~openai/ alias — do not use as true cost",
            "latency_s": "Wall clock for full coach.ask (LLM rounds + chess API + verification)",
            "llm_calls": "From coach usage.llm_calls per answer",
            "tokens": "Per-answer usage.input_tokens / output_tokens / reasoning_tokens / cached_tokens",
        },
        "auto_eval_preserved": True,
        "skill_totals_D": dict(skill_totals),
        "category_means": cat_summary,
        "cases_with_consecutive_repeats": repeat_events,
        "cases_multi_skill": multi_skill,
        "flagged_for_post_eval_review": [r for r in d_detail if r["overhead_flags"]],
        "cases": d_detail,
        "interpretation": [
            "Strategic / near-equal / quiet categories drive most analyze_strategy volume.",
            "Threat/tactics skills appear on threat and tactical cases as expected.",
            "High consecutive analyze_strategy on a single case is the primary candidate for "
            "unnecessary repetition; verify after unblinding whether evidence changed between calls.",
            "ReviewMove count on D includes legitimate move-review cases plus opportunistic reviews.",
        ],
    }
    sealed = OUT / "orchestration_analysis_sealed.json"
    sealed.write_text(json.dumps(findings, indent=2) + "\n")
    # Public summary without case-level system identity mapping beyond category aggregates
    public = {
        "schema": "phase6_cumulative_orchestration_public_summary_v0",
        "note": "Category aggregates only — case-level D traces sealed until ratings lock.",
        "category_means": cat_summary,
        "skill_totals_D": {
            k: skill_totals[k]
            for k in (
                "analyze_strategy",
                "review_move",
                "analyze_tactics",
                "analyze_threats",
                "explore_line",
                "analyze_position",
                "inspect_relationships",
            )
            if k in skill_totals
        },
        "n_cases_with_consecutive_skill_repeat": len({e["id"] for e in repeat_events}),
        "n_cases_flagged_for_post_eval_review": len(findings["flagged_for_post_eval_review"]),
        "sealed_path": str(sealed.name),
    }
    (OUT / "orchestration_public_summary.json").write_text(json.dumps(public, indent=2) + "\n")
    print(json.dumps(public, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Automated evaluation for Phase 6 cumulative C vs D (no keyword-as-reasoning)."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import chess

OUT = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in (json.loads(l) for l in (OUT / "cases.jsonl").read_text().splitlines() if l.strip())}


def load_raw(system: str) -> dict[str, dict]:
    d = OUT / "raw" / system
    rows = {}
    for p in d.glob("*.json"):
        if p.name.startswith("_"):
            continue
        rows[p.stem] = json.loads(p.read_text())
    return rows


def material_language_ok(text: str) -> bool | None:
    """Heuristic only: flag pawn-metaphor for piece wins — not full verification."""
    t = text.lower()
    # If claims "pawns up/down" alongside rook/queen/bishop/knight win language — suspicious
    if re.search(r"\b(\d+|two|three|four)\s+pawns?\s+(up|ahead|down)\b", t) and re.search(
        r"\b(rook|queen|bishop|knight|exchange)\b", t
    ):
        return False
    return None


def analyze_system(system: str, rows: dict[str, dict]) -> dict:
    skills = {
        "analyze_threats",
        "analyze_tactics",
        "analyze_strategy",
        "review_move",
        "consult_knowledge",
    }
    out_rows = []
    for cid, case in CASES.items():
        r = rows.get(cid) or {"id": cid, "error": "missing raw"}
        tools = r.get("tools_called") or []
        claims = r.get("claims") or []
        answer = r.get("answer") or ""
        # legality of any SAN-looking moves in lines
        illegal_line_moves = 0
        board = chess.Board(case["position"]["start_fen"])
        for u in case["position"].get("moves") or []:
            board.push_uci(u)
        for ln in r.get("lines") or []:
            b = board.copy()
            for san in ln.get("sans") or []:
                try:
                    b.push_san(san)
                except Exception:
                    illegal_line_moves += 1
                    break
        claim_verdicts = Counter(c.get("verdict") for c in claims)
        out_rows.append(
            {
                "id": cid,
                "category": case["category"],
                "error": r.get("error"),
                "has_answer": bool(answer),
                "answer_chars": len(answer),
                "tools_called": tools,
                "skill_invocations": [t for t in tools if t in skills],
                "n_llm_calls": (r.get("usage") or {}).get("llm_calls"),
                "latency_s": r.get("latency_s"),
                "cost_usd_raw": r.get("cost_usd_raw"),
                "cost_usd_repaired": r.get("cost_usd_repaired"),
                "input_tokens": (r.get("usage") or {}).get("input_tokens"),
                "output_tokens": (r.get("usage") or {}).get("output_tokens"),
                "reasoning_tokens": (r.get("usage") or {}).get("reasoning_tokens"),
                "claims_n": len(claims),
                "claims_supported": claim_verdicts.get("supported", 0),
                "claims_unsupported": claim_verdicts.get("unsupported", 0)
                + claim_verdicts.get("contradicted", 0),
                "illegal_line_moves": illegal_line_moves,
                "forcedness_language": bool(
                    re.search(r"\b(forced mate|only move|inescapable)\b", answer, re.I)
                ),
                "material_language_flag": material_language_ok(answer),
            }
        )

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 3) if xs else None

    return {
        "system": system,
        "n": len(out_rows),
        "errors": sum(1 for r in out_rows if r.get("error")),
        "missing_answers": sum(1 for r in out_rows if not r.get("has_answer")),
        "mean_latency_s": mean([r["latency_s"] for r in out_rows]),
        "mean_llm_calls": mean([r["n_llm_calls"] for r in out_rows]),
        "sum_cost_usd_repaired": round(sum(r.get("cost_usd_repaired") or 0 for r in out_rows), 6),
        "sum_cost_usd_raw": round(sum(r.get("cost_usd_raw") or 0 for r in out_rows), 6),
        "mean_input_tokens": mean([r["input_tokens"] for r in out_rows]),
        "skill_call_counts": dict(
            Counter(t for r in out_rows for t in (r.get("skill_invocations") or []))
        ),
        "cases_with_illegal_lines": sum(1 for r in out_rows if r["illegal_line_moves"]),
        "forcedness_language_count": sum(1 for r in out_rows if r["forcedness_language"]),
        "rows": out_rows,
        "notes": [
            "Does not score chess insight via keywords.",
            "Claim support ≠ full prose verification.",
            "cost_usd_raw may be 0.0 under model alias; use cost_usd_repaired.",
        ],
    }


def main():
    c = load_raw("C")
    d = load_raw("D")
    report = {
        "schema": "phase6_cumulative_auto_eval_v1",
        "dataset_version": "phase6_cumulative_cd_v1",
        "C": analyze_system("C", c),
        "D": analyze_system("D", d),
    }
    # routing expectations (soft): strategic cases may use analyze_strategy on D
    routing = []
    for cid, case in CASES.items():
        drow = (d.get(cid) or {})
        tools = drow.get("tools_called") or []
        if case["category"] in ("strategic_plan", "near_equal", "quiet_positional"):
            routing.append(
                {
                    "id": cid,
                    "category": case["category"],
                    "used_strategy": "analyze_strategy" in tools,
                    "used_threats": "analyze_threats" in tools,
                    "used_tactics": "analyze_tactics" in tools,
                }
            )
    report["d_routing_soft"] = routing
    # strip heavy rows from top-level write? keep full
    (OUT / "auto_eval.json").write_text(json.dumps(report, indent=2) + "\n")
    # compact print
    compact = {
        "C": {k: report["C"][k] for k in report["C"] if k != "rows"},
        "D": {k: report["D"][k] for k in report["D"] if k != "rows"},
        "d_routing_soft_n_strategy": sum(1 for r in routing if r["used_strategy"]),
    }
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    main()

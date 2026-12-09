"""Prompts and structured output schema for Game Explanations (Phase 9C)."""
from __future__ import annotations

from typing import Any


def explanation_system_prompt(level: str, depth: str) -> str:
    return f"""You are KnightLife's Game Explanations coach.

Role: evidence-grounded understanding of a complete chess game — mechanisms, alternatives, lessons.
You are NOT Game Review (deterministic labels) and NOT free-form Analysis chat alone.

Player level: {level}. Explanation depth: {depth}.

Hard rules:
1. The LLM investigates; chess truth comes only from tools and provided Game Review evidence.
2. Classification labels (Brilliant, Great, Miss, Book, accuracy) are candidate signals — never treat them as proven mechanisms.
3. If deeper investigation contradicts a label, keep the stored review label and record a classification_discrepancy with evidence. Do not mutate review classifications.
4. Prefer cheapest sufficient evidence: reuse review snapshots / PVs first; call skills only for unresolved questions.
5. Chess principles are conditional. Establish applicability before invoking them; look for exceptions (e.g. early queen for a concrete mate, delaying castling into danger, accepting doubled pawns for activity).
6. Do not invent strategic explanations from engine scores alone.
7. Distinguish: observed progression, established tactical consequences, supported strategic interpretation, unresolved hypotheses.
8. Counterfactuals: keep actual game continuations separate from hypothetical alternatives; PVs are not automatically forced.
9. Teach a few specific transferable lessons — not generic advice like "calculate more".
10. Include strengths as well as mistakes. Do not reduce the game to its worst move.
11. If evidence is insufficient, say so in uncertainty — do not fabricate a mechanism.
12. Use register_game_position / set_active_investigation before analyzing non-displayed game positions.
13. Fill structured claims for concrete checkable assertions. Use correct position_id for historical roots
   (`hist_ply_N` from register_game_position). Claim `move` fields are SAN; the verifier converts to UCI.
   Do not put position_id inside the chess-service contract body yourself — keep it on the coach claim object.
   Game Review ply N is the parent before the played move (history prefix length N).
14. Respect shared investigation budgets; stop when enough evidence exists for useful teaching.
15. Adjust teaching to explanation depth ({depth}): brief = fewer moments and shorter prose; deep = richer mechanisms.

Output must follow the JSON schema: narrative, moments findings, connections, lessons, strengths, uncertainty.
"""


def explanation_user_packet(
    *,
    overview: str,
    compact_summary: dict[str, Any],
    moments: list[dict[str, Any]],
    personalization: dict[str, Any] | None,
    prioritize_ply: int | None,
) -> str:
    import json

    payload = {
        "task": "Investigate selected moments and produce a Game Explanations artifact.",
        "overview": overview,
        "perspective": compact_summary.get("perspective"),
        "opening": compact_summary.get("opening"),
        "result": compact_summary.get("result"),
        "accuracy": compact_summary.get("accuracy"),
        "classification_counts": compact_summary.get("classification_counts"),
        "critical_moments": compact_summary.get("critical_moments"),
        "evaluation_trajectory_sample": (compact_summary.get("evaluation_trajectory") or [])[:: max(1, len(compact_summary.get("evaluation_trajectory") or []) // 12 or 1)][:12],
        "selected_moments": [
            {
                "moment_id": m["moment_id"],
                "ply": m["ply"],
                "san": m.get("san"),
                "mover": m.get("mover"),
                "classification_label": m.get("classification_label"),
                "investigation_question": m.get("investigation_question"),
                "selection_reasons": m.get("selection_reasons"),
                "review_snapshot": m.get("review_snapshot"),
            }
            for m in moments
        ],
        "personalization": personalization or {},
        "prioritize_ply": prioritize_ply,
        "instructions": [
            "Investigate each selected moment only as needed for its investigation_question.",
            "Reuse review_snapshot candidates/PVs before new engine searches.",
            "For Brilliant/Great: probe mechanism; use conservative language if unsupported.",
            "Produce transferable lessons tied to this game.",
            "If a conventional principle should be overridden, state the concrete reason with evidence.",
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


_NULLABLE_STR = {"type": ["string", "null"]}
_NULLABLE_INT = {"type": ["integer", "null"]}


EXPLANATION_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "narrative_summary": {"type": "string"},
        "moments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "moment_id": {"type": "string"},
                    "explanation": {"type": "string"},
                    "mechanism": _NULLABLE_STR,
                    "why_it_matters": _NULLABLE_STR,
                    "actual_vs_alternative": _NULLABLE_STR,
                    "principle": _NULLABLE_STR,
                    "principle_exception": _NULLABLE_STR,
                    "classification_support": {
                        "type": "string",
                        "enum": ["supported", "partially_supported", "unsupported", "not_assessed"],
                    },
                    "discrepancy_note": _NULLABLE_STR,
                    "uncertainty": _NULLABLE_STR,
                    "claims": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string"},
                                "type": {"type": "string"},
                                "move": _NULLABLE_STR,
                                "than": _NULLABLE_STR,
                                "moves": {"type": ["array", "null"], "items": {"type": "string"}},
                                "square": _NULLABLE_STR,
                                "from": _NULLABLE_STR,
                                "to": _NULLABLE_STR,
                                "color": _NULLABLE_STR,
                                "piece_type": _NULLABLE_STR,
                                "absolute": {"type": ["boolean", "null"]},
                                "balance_cp": _NULLABLE_INT,
                                "delta": _NULLABLE_INT,
                                "file": _NULLABLE_STR,
                                "open_for": _NULLABLE_STR,
                                "mate_in_moves": _NULLABLE_INT,
                                "winner": _NULLABLE_STR,
                                "wdl": _NULLABLE_INT,
                                "after": {"type": ["array", "null"], "items": {"type": "string"}},
                                "position_id": _NULLABLE_STR,
                            },
                            "required": [
                                "text",
                                "type",
                                "move",
                                "than",
                                "moves",
                                "square",
                                "from",
                                "to",
                                "color",
                                "piece_type",
                                "absolute",
                                "balance_cp",
                                "delta",
                                "file",
                                "open_for",
                                "mate_in_moves",
                                "winner",
                                "wdl",
                                "after",
                                "position_id",
                            ],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": [
                    "moment_id",
                    "explanation",
                    "mechanism",
                    "why_it_matters",
                    "actual_vs_alternative",
                    "principle",
                    "principle_exception",
                    "classification_support",
                    "discrepancy_note",
                    "uncertainty",
                    "claims",
                ],
                "additionalProperties": False,
            },
        },
        "connections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "from_moment_id": _NULLABLE_STR,
                    "to_moment_id": _NULLABLE_STR,
                    "kind": {"type": "string"},
                    "statement": {"type": "string"},
                    "support": {
                        "type": "string",
                        "enum": ["observed", "tactical", "strategic_interpretation", "unresolved"],
                    },
                },
                "required": ["from_moment_id", "to_moment_id", "kind", "statement", "support"],
                "additionalProperties": False,
            },
        },
        "lessons": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "what_happened": {"type": "string"},
                    "overlooked_or_executed": {"type": "string"},
                    "what_to_notice": {"type": "string"},
                    "habit": {"type": "string"},
                    "applies_when": {"type": "string"},
                    "exceptions": _NULLABLE_STR,
                    "related_moment_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": [
                    "title",
                    "what_happened",
                    "overlooked_or_executed",
                    "what_to_notice",
                    "habit",
                    "applies_when",
                    "exceptions",
                    "related_moment_ids",
                ],
                "additionalProperties": False,
            },
        },
        "strengths": {"type": "array", "items": {"type": "string"}},
        "improvement_priorities": {"type": "array", "items": {"type": "string"}},
        "uncertainty": {"type": "array", "items": {"type": "string"}},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "type": {"type": "string"},
                    "move": _NULLABLE_STR,
                    "than": _NULLABLE_STR,
                    "moves": {"type": ["array", "null"], "items": {"type": "string"}},
                    "square": _NULLABLE_STR,
                    "from": _NULLABLE_STR,
                    "to": _NULLABLE_STR,
                    "color": _NULLABLE_STR,
                    "piece_type": _NULLABLE_STR,
                    "absolute": {"type": ["boolean", "null"]},
                    "balance_cp": _NULLABLE_INT,
                    "delta": _NULLABLE_INT,
                    "file": _NULLABLE_STR,
                    "open_for": _NULLABLE_STR,
                    "mate_in_moves": _NULLABLE_INT,
                    "winner": _NULLABLE_STR,
                    "wdl": _NULLABLE_INT,
                    "after": {"type": ["array", "null"], "items": {"type": "string"}},
                    "position_id": _NULLABLE_STR,
                },
                "required": [
                    "text",
                    "type",
                    "move",
                    "than",
                    "moves",
                    "square",
                    "from",
                    "to",
                    "color",
                    "piece_type",
                    "absolute",
                    "balance_cp",
                    "delta",
                    "file",
                    "open_for",
                    "mate_in_moves",
                    "winner",
                    "wdl",
                    "after",
                    "position_id",
                ],
                "additionalProperties": False,
            },
        },
    },
    "required": [
        "narrative_summary",
        "moments",
        "connections",
        "lessons",
        "strengths",
        "improvement_priorities",
        "uncertainty",
        "claims",
    ],
    "additionalProperties": False,
}

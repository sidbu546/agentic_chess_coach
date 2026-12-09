"""Versioned Game Explanations artifact (Phase 9C).

Stores structured findings and provenance — not chain-of-thought.
"""
from __future__ import annotations

from typing import Any, Literal

ARTIFACT_SCHEMA_VERSION = "knightlife.game_explanations.v1"
ExplanationStatus = Literal[
    "queued",
    "selecting",
    "investigating",
    "synthesizing",
    "verifying",
    "completed",
    "partial",
    "failed",
    "cancelled",
]


def empty_artifact(
    *,
    explanation_id: str,
    game_id: str | None,
    revision_id: str | None,
    analysis_job_id: str | None,
    review_methodology: str | None,
    perspective: str,
    personalization: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "schema_version": ARTIFACT_SCHEMA_VERSION,
        "explanation_id": explanation_id,
        "status": "queued",
        "game_id": game_id,
        "revision_id": revision_id,
        "analysis_job_id": analysis_job_id,
        "review_methodology_version": review_methodology,
        "perspective": perspective,  # white | black | observer
        "overview": None,
        "selected_moments": [],
        "episodes": [],
        "narrative": None,
        "connections": [],
        "lessons": [],
        "strengths": [],
        "improvement_priorities": [],
        "personalization_used": personalization or {},
        "classification_notes": [],
        "uncertainty": [],
        "limitations": [
            "Classification labels are candidate signals, not explanations.",
            "Brilliant/Great methodology limitations from Phase 9B.1 still apply.",
            "In-session explanation artifacts are lost on coach restart.",
            "Verification of structured claims does not prove all prose is correct.",
        ],
        "diagnostics": {
            "moments_selected": 0,
            "moments_investigated": 0,
            "evidence_reused": 0,
            "additional_engine_searches": 0,
            "skill_invocations": {},
            "llm_calls": 0,
            "input_tokens": None,
            "output_tokens": None,
            "reasoning_tokens": None,
            "cost_usd": None,
            "verification_attempts": 0,
            "elapsed_ms": 0,
            "stages_ms": {},
            "cancelled": False,
            "budget": None,
        },
        "model": None,
        "config": None,
        "error": None,
        "user_facing": {
            "title": None,
            "summary": None,
            "sections": [],
        },
    }


def moment_stub(
    *,
    moment_id: str,
    ply: int,
    san: str | None,
    mover: str | None,
    classification: str | None,
    reason_codes: list[str],
    node_id: str | None,
    position_key: str | None,
    question: str,
    selection_reasons: list[str],
    review_snapshot: dict[str, Any],
) -> dict[str, Any]:
    return {
        "moment_id": moment_id,
        "ply": ply,
        "san": san,
        "mover": mover,
        "classification_label": classification,
        "classification_is_signal_only": True,
        "reason_codes": reason_codes,
        "node_id": node_id,
        "position_key": position_key,
        "investigation_question": question,
        "selection_reasons": selection_reasons,
        "review_snapshot": review_snapshot,
        "findings": [],
        "actual_continuation": None,
        "alternatives": [],
        "mechanisms": [],
        "principles": [],
        "principle_exceptions": [],
        "classification_discrepancy": None,
        "uncertainty": [],
        "status": "selected",
        "playable_lines": [],
    }

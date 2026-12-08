"""Tablebase vs engine evidence precedence for endgame coaching (Phase 8D).

Keeps separate channels:
  A. Theoretical outcome (tablebase when available)
  B. Actual-game / clock caveats (50-move cursed/blessed)
  C. Engine-supported move-quality estimates
  D. Technique alignment
  E. Practical / pedagogical interpretation

Never silently maps WDL into artificial centipawns.
Never claims same-WDL moves are equal in every respect.
"""
from __future__ import annotations

from typing import Any


CHANNELS = (
    "theoretical_outcome",
    "actual_game_clock",
    "engine_move_quality",
    "technique_alignment",
    "practical_pedagogy",
)


def _tb_available(tb: dict[str, Any] | None) -> bool:
    if not tb:
        return False
    if tb.get("available") is False:
        return False
    if tb.get("probe_status") and tb.get("probe_status") != "ok":
        return False
    return tb.get("root_wdl") is not None or (tb.get("raw_outcome") or {}).get("wdl") is not None


def reconcile_review_move_evidence(
    review_payload: dict[str, Any],
    *,
    tablebase_evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Attach an explicit precedence block to a ReviewMove (+ optional TB overlay) payload.

    Does not rewrite engine verdict fields. Adds ``evidence_channels`` and
    ``precedence`` so the agent cannot treat engine cp as theoretical outcome.
    """
    tb = tablebase_evidence if tablebase_evidence is not None else review_payload.get("tablebase_evidence")
    verdict = review_payload.get("verdict") or review_payload.get("classification")
    license_text = review_payload.get("explanation_license") or ""

    theoretical: dict[str, Any] = {
        "channel": "theoretical_outcome",
        "established": False,
        "source": None,
        "wdl": None,
        "outcome_transition": None,
        "note": "No exact tablebase outcome for this root/move scope.",
    }
    clock: dict[str, Any] = {
        "channel": "actual_game_clock",
        "note": "Fresh-counter / Syzygy WDL is not automatic actual-game proof when 50-move intervenes.",
    }
    engine_ch: dict[str, Any] = {
        "channel": "engine_move_quality",
        "verdict": verdict,
        "explanation_license": license_text,
        "note": "Engine estimates remain separate from theoretical WDL.",
    }

    conflicts: list[str] = []
    guidance: list[str] = []

    if _tb_available(tb):
        root_wdl = tb.get("root_wdl")
        if root_wdl is None:
            root_wdl = (tb.get("raw_outcome") or {}).get("wdl")
        theoretical.update(
            {
                "established": True,
                "source": "tablebase",
                "wdl": root_wdl,
                "outcome_transition": tb.get("outcome_transition") or tb.get("relation_to_root"),
                "root_player_outcome_class": tb.get("root_player_outcome_class"),
                "normalized": tb.get("normalized") or tb.get("normalized_outcome"),
                "note": (
                    "When tablebase establishes theoretical outcome under compatible semantics, "
                    "it precedes engine centipawn narration for that proposition."
                ),
            }
        )
        clock_info = tb.get("clock") or {}
        if clock_info:
            clock["clock"] = clock_info
            clock["note"] = (
                "Distinguish theoretical WDL from cursed/blessed 50-move caveats; "
                "do not treat raw WDL preservation as proof of actual-game outcome preservation."
            )

        transition = tb.get("outcome_transition") or tb.get("relation_to_root")
        # Conflict heuristics (compatible scopes only): TB draw vs engine "winning" language
        if root_wdl == 0 and verdict in {"best", "good", "inaccuracy", "mistake", "blunder"}:
            guidance.append(
                "Root is a tablebase theoretical draw (WDL=0). "
                "Do not describe the position as a theoretical win because Stockfish shows a positive cp."
            )
        if transition in {"outcome_worsened", "worsens"}:
            guidance.append(
                "Tablebase shows this move worsens the theoretical outcome. "
                "Do not claim it preserves the win merely because a shallow engine search prefers it."
            )
        if transition in {"outcome_preserved", "preserves"}:
            guidance.append(
                "Move preserves theoretical WDL class among examined evidence. "
                "Same-WDL peers may still differ in DTZ, technique alignment, and teaching value."
            )
            if verdict in {"mistake", "blunder"}:
                conflicts.append(
                    "Engine quality verdict is harsh while tablebase classifies the move as outcome-preserving. "
                    "Prefer theoretical channel for win/draw/loss claims; keep engine channel for practical preference only."
                )

    technique = {
        "channel": "technique_alignment",
        "note": "Milestone geometry and technique progress are not theoretical outcome proofs.",
    }
    pedagogy = {
        "channel": "practical_pedagogy",
        "note": (
            "Instructional preference (bridge-building, active rook, etc.) is separate from "
            "outcome preservation and from engine move quality."
        ),
    }

    precedence = {
        "policy": "phase8d_endgame_evidence_precedence",
        "rule": (
            "For a proposition under compatible semantics, exact tablebase theoretical outcome "
            "precedes engine evaluation narration. Engine quality, technique alignment, and "
            "pedagogy remain separately reportable and must not be collapsed into WDL."
        ),
        "conflicts": conflicts,
        "guidance": guidance,
        "when_tb_unavailable": "Preserve existing engine-only ReviewMove behavior; do not fabricate exact evidence.",
    }

    block = {
        "channels": {
            "theoretical_outcome": theoretical,
            "actual_game_clock": clock,
            "engine_move_quality": engine_ch,
            "technique_alignment": technique,
            "practical_pedagogy": pedagogy,
        },
        "precedence": precedence,
    }
    out = dict(review_payload)
    out["evidence_channels"] = block
    return out


def teaching_precedence_summary(evidence_channels: dict[str, Any] | None) -> str:
    """Compact prompt-facing summary for the agent."""
    if not evidence_channels:
        return ""
    prec = evidence_channels.get("precedence") or {}
    theo = (evidence_channels.get("channels") or {}).get("theoretical_outcome") or {}
    lines = [
        "Evidence precedence (Phase 8D):",
        f"- Policy: {prec.get('rule', '')}",
    ]
    if theo.get("established"):
        lines.append(
            f"- Theoretical outcome established via tablebase: WDL={theo.get('wdl')}, "
            f"transition={theo.get('outcome_transition')}."
        )
    else:
        lines.append("- No exact tablebase theoretical outcome in scope; do not invent one.")
    for g in (prec.get("guidance") or [])[:4]:
        lines.append(f"- Guidance: {g}")
    for c in (prec.get("conflicts") or [])[:3]:
        lines.append(f"- Conflict: {c}")
    return "\n".join(lines)

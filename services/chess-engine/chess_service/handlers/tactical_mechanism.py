"""POST /v1/analyze-tactics: tactical mechanism investigation (Phase 6D.2)."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..errors import engine_unavailable
from ..skills.tactical_mechanism import analyze_tactics as run_skill
from .boards import board_from_ref


def analyze_tactics(request: dict, pool: EnginePool | None) -> dict:
    if pool is None:
        raise engine_unavailable()
    board = board_from_ref(request["position"])
    body = run_skill(
        board,
        pool,
        objective=request.get("objective") or "identify_mechanisms",
        candidate_move=request.get("candidate_move"),
        comparison_move=request.get("comparison_move"),
        mechanism_hypothesis=request.get("mechanism_hypothesis"),
        focus_squares=request.get("focus_squares"),
    )
    return {"schema_version": SCHEMA_VERSION, **body}

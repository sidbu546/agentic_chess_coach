"""POST /v1/analyze-endgame: complex endgame investigation (Phase 8D)."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..errors import engine_unavailable
from ..skills.endgame_investigation import analyze_endgame as run_skill
from .boards import board_from_ref


def analyze_endgame(request: dict, pool: EnginePool | None) -> dict:
    if pool is None:
        raise engine_unavailable()
    board = board_from_ref(request["position"])
    body = run_skill(
        board,
        pool,
        objective=request.get("objective") or "assess_conversion",
        candidate_move=request.get("candidate_move"),
        comparison_move=request.get("comparison_move"),
        technique_id=request.get("technique_id"),
        strategic_hypothesis=request.get("strategic_hypothesis"),
        include_tablebase=bool(request.get("include_tablebase", True)),
    )
    return {"schema_version": SCHEMA_VERSION, **body}

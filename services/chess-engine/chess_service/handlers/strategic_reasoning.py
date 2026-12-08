"""POST /v1/analyze-strategy: strategic/positional investigation (Phase 6D.3)."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..errors import engine_unavailable
from ..skills.strategic_reasoning import analyze_strategy as run_skill
from .boards import board_from_ref


def analyze_strategy(request: dict, pool: EnginePool | None) -> dict:
    if pool is None:
        raise engine_unavailable()
    board = board_from_ref(request["position"])
    body = run_skill(
        board,
        pool,
        objective=request.get("objective") or "assess_opportunities",
        candidate_move=request.get("candidate_move"),
        comparison_move=request.get("comparison_move"),
        strategic_hypothesis=request.get("strategic_hypothesis"),
        focus_squares=request.get("focus_squares"),
    )
    return {"schema_version": SCHEMA_VERSION, **body}

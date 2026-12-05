"""POST /v1/analyze-threats: structured threat investigation (Phase 6D.1 skill)."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..errors import engine_unavailable
from ..skills.threat_analysis import analyze_threats as run_skill
from .boards import board_from_ref


def analyze_threats(request: dict, pool: EnginePool | None) -> dict:
    if pool is None:
        raise engine_unavailable()
    board = board_from_ref(request["position"])
    body = run_skill(
        board,
        pool,
        objective=request.get("objective") or "immediate_opportunities",
        proposed_move=request.get("proposed_move"),
        candidate_move=request.get("candidate_move"),
        focus_squares=request.get("focus_squares"),
    )
    return {"schema_version": SCHEMA_VERSION, **body}

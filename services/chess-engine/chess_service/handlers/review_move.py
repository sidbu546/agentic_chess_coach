"""POST /v1/review-move: structured move review (Phase 4 skill)."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..errors import engine_unavailable
from ..skills.review_move import review_move as run_skill
from .boards import board_from_ref


def review_move(request: dict, pool: EnginePool | None) -> dict:
    if pool is None:
        raise engine_unavailable()
    board = board_from_ref(request["position"])
    body = run_skill(board, request["move"], pool)
    return {"schema_version": SCHEMA_VERSION, **body}

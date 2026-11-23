"""POST /v1/analyze: Stockfish MultiPV analysis."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.budgets import from_contract
from ..engine.pool import EnginePool
from ..engine.search import analyse
from ..engine.types import EngineTimeout, EngineUnavailable
from ..errors import engine_timeout, engine_unavailable
from ..rules.status import game_status
from . import contract_v02 as wire
from .boards import board_from_ref
from .scoring import analysis_block


def analyze(request: dict, pool: EnginePool | None) -> dict:
    """Validate/build the position first; only then touch the engine."""
    board = board_from_ref(request["position"])
    _, multipv = from_contract(request.get("limits"))
    base = {
        "schema_version": SCHEMA_VERSION,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
    }
    if pool is None:
        raise engine_unavailable()
    if board.is_game_over():
        engine = pool.engine_id.as_wire() if pool.engine_id else {"name": "Stockfish", "version": "unknown"}
        return {**base, "analysis": {
            "engine": engine, "depth": 0, "nodes": 0, "time_ms": 0, "multipv": multipv, "candidates": [],
        }}
    try:
        result = analyse(pool, board, request.get("limits"))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    return {**base, "analysis": analysis_block(result, multipv, board)}

"""POST /v1/endgame-context: deterministic endgame technique intelligence (Phase 8B)."""
from __future__ import annotations

from ..engine.pool import EnginePool
from ..endgames.context_service import build_endgame_context_response


def endgame_context(request: dict, pool: EnginePool | None = None) -> dict:
    _ = pool  # no Stockfish required
    return build_endgame_context_response(request)

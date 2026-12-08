"""POST /v1/opening-context: deterministic opening intelligence (Phase 7C)."""
from __future__ import annotations

from ..engine.pool import EnginePool
from ..openings.service import build_opening_context_response


def opening_context(request: dict, pool: EnginePool | None = None) -> dict:
    """No engine pool required. Stockfish is never invoked."""
    _ = pool
    return build_opening_context_response(request)

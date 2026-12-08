"""POST /v1/tablebase-probe: optional exact endgame evidence (Phase 8A)."""
from __future__ import annotations

from ..endgames.service import build_tablebase_probe_response
from ..engine.pool import EnginePool


def tablebase_probe(request: dict, pool: EnginePool | None = None) -> dict:
    """No Stockfish. Engine pool ignored."""
    _ = pool
    return build_tablebase_probe_response(request)

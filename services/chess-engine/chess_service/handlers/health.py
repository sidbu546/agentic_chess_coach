"""GET /v1/health."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool


def health(pool: EnginePool | None) -> dict:
    """ok + engine identity when Stockfish is usable; degraded + null engine otherwise."""
    if pool is not None and not pool.degraded and pool.engine_id is not None:
        return {
            "schema_version": SCHEMA_VERSION,
            "status": "ok",
            "engine": pool.engine_id.as_wire(),
        }
    return {"schema_version": SCHEMA_VERSION, "status": "degraded", "engine": None}

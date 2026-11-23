"""Stockfish engine subsystem.

Owns process lifecycle, the size-one search queue, caching and internal search types.
Handlers call into this package; the rules layer never does.
"""

from .pool import EnginePool
from .types import EngineId, EngineTimeout, EngineUnavailable, SearchRequest, SearchResult

__all__ = [
    "EnginePool",
    "EngineId",
    "EngineTimeout",
    "EngineUnavailable",
    "SearchRequest",
    "SearchResult",
]

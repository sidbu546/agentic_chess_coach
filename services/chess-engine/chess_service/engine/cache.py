"""In-memory LRU cache for complete (non-truncated) search results."""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock

from .types import SearchResult


class SearchCache:
    def __init__(self, max_entries: int = 256):
        self.max_entries = max_entries
        self._entries: OrderedDict[tuple, SearchResult] = OrderedDict()
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: tuple) -> SearchResult | None:
        with self._lock:
            result = self._entries.get(key)
            if result is None:
                self.misses += 1
                return None
            self._entries.move_to_end(key)
            self.hits += 1
            return SearchResult(
                id=result.id,
                lines=result.lines,
                depth=result.depth,
                nodes=result.nodes,
                time_ms=result.time_ms,
                engine=result.engine,
                truncated=result.truncated,
                stable=result.stable,
                from_cache=True,
            )

    def put(self, key: tuple, result: SearchResult) -> None:
        if result.truncated:
            return
        with self._lock:
            self._entries[key] = SearchResult(
                id=result.id,
                lines=result.lines,
                depth=result.depth,
                nodes=result.nodes,
                time_ms=result.time_ms,
                engine=result.engine,
                truncated=False,
                stable=result.stable,
                from_cache=False,
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

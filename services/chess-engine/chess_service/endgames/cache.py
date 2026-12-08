"""Bounded in-memory cache for raw tablebase evidence."""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock
from typing import Any


class BoundedTBCache:
    def __init__(self, max_entries: int = 512):
        self.max_entries = max(1, int(max_entries))
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            if key not in self._data:
                self.misses += 1
                return None
            self.hits += 1
            self._data.move_to_end(key)
            return dict(self._data[key])

    def put(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = dict(value)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"size": len(self._data), "hits": self.hits, "misses": self.misses, "max": self.max_entries}


# Process-wide shared cache (request budgets still limit probe counts).
GLOBAL_TB_CACHE = BoundedTBCache()

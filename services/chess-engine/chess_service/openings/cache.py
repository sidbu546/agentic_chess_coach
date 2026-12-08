"""Small bounded in-memory LRU for opening fingerprints."""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class BoundLRU:
    def __init__(self, max_items: int = 512):
        self.max_items = max_items
        self._data: OrderedDict[str, Any] = OrderedDict()
        self._lock = Lock()
        self.hits = 0
        self.misses = 0

    def get_or_set(self, key: str, factory: Callable[[], T]) -> T:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                self.hits += 1
                return self._data[key]
            self.misses += 1
        value = factory()
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.max_items:
                self._data.popitem(last=False)
        return value

    def stats(self) -> dict:
        with self._lock:
            return {
                "size": len(self._data),
                "max_items": self.max_items,
                "hits": self.hits,
                "misses": self.misses,
            }


FINGERPRINT_CACHE = BoundLRU(512)


def invalidate_fingerprint_cache() -> None:
    """Drop cached fingerprints (call after position-key semantics change).

    Clears in place so modules that imported ``FINGERPRINT_CACHE`` by name
    continue to reference the same object.
    """
    with FINGERPRINT_CACHE._lock:
        FINGERPRINT_CACHE._data.clear()
        FINGERPRINT_CACHE.hits = 0
        FINGERPRINT_CACHE.misses = 0

"""Tablebase provider protocol."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import chess

from ..types import RawOutcome


@dataclass
class ProviderProbeResult:
    ok: bool
    provider: str
    raw: RawOutcome = field(default_factory=RawOutcome)
    coverage: str = "unknown"
    failure: str | None = None
    limitations: list[str] = field(default_factory=list)
    moves: list[dict[str, Any]] = field(default_factory=list)
    # Provider-native move list (e.g. Lichess) — avoids N remote child probes.
    latency_ms: float | None = None
    cache_hit: bool = False
    provenance: dict[str, Any] = field(default_factory=dict)


class TablebaseProvider(Protocol):
    name: str

    def configured(self) -> bool: ...

    def probe(self, board: chess.Board) -> ProviderProbeResult: ...

"""Internal search request/result types. Not part of the v0.2 wire contract."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence
from uuid import uuid4

import chess


@dataclass(frozen=True)
class EngineId:
    name: str
    version: str

    def as_wire(self) -> dict:
        return {"name": self.name, "version": self.version}


@dataclass(frozen=True)
class LimitSpec:
    """How far to search. At most one of depth / movetime_ms / nodes is set for a public call.

    Named budgets (STANDARD / DEEP) are for later experiments; Phase 2 still honours
    the caller's contract limits.
    """

    depth: int | None = None
    movetime_ms: int | None = None
    nodes: int | None = None
    name: str | None = None  # "standard" | "deep" | None

    def cache_key(self) -> tuple:
        return (self.depth, self.movetime_ms, self.nodes, self.name)

    def describe(self) -> str:
        if self.nodes is not None:
            return f"nodes={self.nodes}"
        if self.movetime_ms is not None:
            return f"movetime_ms={self.movetime_ms}"
        if self.depth is not None:
            return f"depth={self.depth}"
        return "default"


@dataclass(frozen=True)
class SearchRequest:
    window_fen: str
    moves: tuple[str, ...]
    limit: LimitSpec
    multipv: int = 1
    root_moves: tuple[str, ...] | None = None
    search_id: str = field(default_factory=lambda: uuid4().hex[:12])

    def board(self) -> chess.Board:
        board = chess.Board(self.window_fen)
        for uci in self.moves:
            board.push_uci(uci)
        return board

    def cache_key(self, engine: EngineId, threads: int, hash_mb: int) -> tuple:
        roots = None if self.root_moves is None else tuple(sorted(self.root_moves))
        return (
            engine.name,
            engine.version,
            threads,
            hash_mb,
            self.window_fen,
            self.moves,
            self.limit.cache_key(),
            self.multipv,
            roots,
        )


@dataclass(frozen=True)
class SearchLine:
    rank: int
    pv: tuple[chess.Move, ...]
    cp: int | None
    mate: int | None
    depth: int

    @property
    def score_white(self) -> dict:
        if self.mate is not None:
            return {"type": "mate", "value": self.mate, "pov": "white"}
        assert self.cp is not None
        return {"type": "cp", "value": self.cp, "pov": "white"}


@dataclass(frozen=True)
class SearchResult:
    id: str
    lines: tuple[SearchLine, ...]
    depth: int
    nodes: int
    time_ms: int
    engine: EngineId
    truncated: bool
    stable: bool
    from_cache: bool


class EngineError(Exception):
    """Base class for engine failures that map to contract 503s."""


class EngineUnavailable(EngineError):
    pass


class EngineTimeout(EngineError):
    pass

"""Shared server-owned investigation budgets for composed skills (Phase 6D.2).

Nested skills must charge the same Budget instance so Threat Analysis cannot
reset a fresh call budget when composed under Tactical Mechanism Analysis.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..engine.budgets import LimitSpec
from ..engine.types import SearchResult


@dataclass
class SharedBudget:
    name: str
    nodes: int
    max_engine_calls: int
    max_candidates: int = 5
    max_defenses: int = 4
    max_hypotheses: int = 4
    engine_calls: int = 0
    nodes_used: int = 0
    exhausted: bool = False
    notes: list[str] = field(default_factory=list)
    searches: list[dict] = field(default_factory=list)

    def limit(self) -> LimitSpec:
        return LimitSpec(nodes=self.nodes, name=self.name)

    def charge(self, result: SearchResult, *, role: str, multipv: int = 1, root_moves: list[str] | None = None) -> None:
        self.engine_calls += 1
        self.nodes_used += int(result.nodes or 0)
        meta = {
            "id": result.id,
            "role": role,
            "engine": result.engine.as_wire(),
            "budget_name": self.name,
            "nodes": result.nodes,
            "depth": result.depth,
            "time_ms": result.time_ms,
            "multipv": multipv,
            "truncated": result.truncated,
            "from_cache": result.from_cache,
        }
        if root_moves is not None:
            meta["root_moves"] = root_moves
        self.searches.append(meta)
        if self.engine_calls >= self.max_engine_calls:
            self.exhausted = True
            self.notes.append("engine-call budget exhausted")

    def as_wire(self) -> dict:
        return {
            "name": self.name,
            "nodes_budget": self.nodes,
            "nodes_used": self.nodes_used,
            "engine_calls": self.engine_calls,
            "max_engine_calls": self.max_engine_calls,
            "max_candidates": self.max_candidates,
            "max_defenses": self.max_defenses,
            "max_hypotheses": self.max_hypotheses,
            "exhausted": self.exhausted,
            "notes": list(self.notes),
        }

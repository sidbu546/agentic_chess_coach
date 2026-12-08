"""Search limits: honour the v0.2 contract, keep named node budgets for later."""
from __future__ import annotations

import chess.engine

from .types import LimitSpec

# Contract default when the caller sets no depth / movetime / nodes.
DEFAULT_DEPTH = 16

# Named node budgets. Public analyze/compare still honour caller Limits by default.
STANDARD_NODES = 250_000
DEEP_NODES = 1_000_000
# Frozen Phase 4 review_move experimental budget (server policy; not caller-tunable).
REVIEW_MOVE_NODES = 150_000
# Phase 6D.1 threat_analysis skill budget (server policy; not caller-tunable).
THREAT_ANALYSIS_NODES = 80_000
TACTICAL_MECHANISM_NODES = 80_000
STRATEGIC_REASONING_NODES = 80_000
ENDGAME_INVESTIGATION_NODES = 80_000

NAMED = {
    "standard": LimitSpec(nodes=STANDARD_NODES, name="standard"),
    "deep": LimitSpec(nodes=DEEP_NODES, name="deep"),
    "review_move": LimitSpec(nodes=REVIEW_MOVE_NODES, name="review_move"),
    "threat_analysis": LimitSpec(nodes=THREAT_ANALYSIS_NODES, name="threat_analysis"),
    "tactical_mechanism": LimitSpec(nodes=TACTICAL_MECHANISM_NODES, name="tactical_mechanism"),
    "strategic_reasoning": LimitSpec(nodes=STRATEGIC_REASONING_NODES, name="strategic_reasoning"),
    "endgame_investigation": LimitSpec(nodes=ENDGAME_INVESTIGATION_NODES, name="endgame_investigation"),
}


def from_contract(limits: dict | None) -> tuple[LimitSpec, int]:
    """Parse a contract `Limits` object into (search limit, multipv)."""
    limits = limits or {}
    multipv = int(limits.get("multipv", 3))
    if "nodes" in limits:
        return LimitSpec(nodes=int(limits["nodes"])), multipv
    if "movetime_ms" in limits:
        return LimitSpec(movetime_ms=int(limits["movetime_ms"])), multipv
    if "depth" in limits:
        return LimitSpec(depth=int(limits["depth"])), multipv
    return LimitSpec(depth=DEFAULT_DEPTH), multipv


def named(name: str) -> LimitSpec:
    try:
        return NAMED[name]
    except KeyError as exc:
        raise KeyError(f"unknown budget {name!r}; choose standard or deep") from exc


def to_uci(limit: LimitSpec) -> chess.engine.Limit:
    """A python-chess Limit. Unset fields become the contract default depth."""
    if limit.nodes is not None:
        return chess.engine.Limit(nodes=limit.nodes)
    if limit.movetime_ms is not None:
        return chess.engine.Limit(time=limit.movetime_ms / 1000.0)
    depth = DEFAULT_DEPTH if limit.depth is None else limit.depth
    return chess.engine.Limit(depth=depth)


def soft_timeout_s(limit: LimitSpec, floor_s: float = 2.0, depth_s: float = 0.5) -> float:
    """How long to wait before treating a search as stuck (soft)."""
    if limit.movetime_ms is not None:
        return max(floor_s, limit.movetime_ms / 1000.0 + 1.0)
    if limit.nodes is not None:
        # Rough upper bound: assume a slow 100 kn/s machine.
        return max(floor_s, limit.nodes / 100_000.0 + 2.0)
    depth = DEFAULT_DEPTH if limit.depth is None else limit.depth
    return max(floor_s, depth * depth_s + 2.0)


def hard_timeout_s(limit: LimitSpec, grace_s: float) -> float:
    """Kill-and-restart deadline: soft timeout plus a grace period."""
    return soft_timeout_s(limit) + max(1.0, grace_s)

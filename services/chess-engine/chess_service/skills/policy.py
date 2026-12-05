"""Frozen Phase 4 review_move policy (server-owned; not caller-tunable)."""
from __future__ import annotations

import math

from ..engine.budgets import REVIEW_MOVE_NODES

# Frozen from Phase 3 calibration / Phase 3B.
EPSILON = 0.015
DELTA = 0.10
BUDGET_NAME = "review_move"
NODES = REVIEW_MOVE_NODES
SEVERITY = "lichess_logistic"
LICHESS_K = 0.00368208
MATE_CP = 10_000

# Conservative boundary bands: prefer weaker pedagogical claims near gates.
BOUNDARY_SLACK = 0.002


def expected_score(cp: int) -> float:
    """Mover-perspective expected score in [0, 1] via the web Lichess logistic."""
    return 1.0 / (1.0 + math.exp(-LICHESS_K * cp))


def score_to_mover_cp(score: dict, mover_is_white: bool) -> int:
    if score["type"] == "mate":
        value = MATE_CP if score["value"] > 0 else -MATE_CP
    else:
        value = int(score["value"])
    return value if mover_is_white else -value


def expected_gap(best_score: dict, reviewed_score: dict, mover_is_white: bool) -> float:
    """Advantage of best over reviewed in expected-score units (mover POV)."""
    best_cp = score_to_mover_cp(best_score, mover_is_white)
    reviewed_cp = score_to_mover_cp(reviewed_score, mover_is_white)
    return expected_score(best_cp) - expected_score(reviewed_cp)


def classify_gap(gap: float, *, reviewed_is_best: bool) -> tuple[str, str]:
    """Return (verdict, explanation_mode) before anchor investigation.

    MEANINGFULLY_WORSE still needs an anchor pass to choose CONCRETE vs GRADUAL.
    """
    if reviewed_is_best:
        return "BEST", "NONE"
    # Conservative near ε: treat as equal.
    if gap < EPSILON + BOUNDARY_SLACK:
        return "EFFECTIVELY_EQUAL", "NONE"
    # Conservative near δ: treat as slight rather than meaningful.
    if gap < DELTA - BOUNDARY_SLACK:
        return "SLIGHTLY_WORSE", "SLIGHT_ONLY"
    return "MEANINGFULLY_WORSE", "GRADUAL"  # GRADUAL until anchor confirms CONCRETE


def policy_block() -> dict:
    return {
        "budget_name": BUDGET_NAME,
        "nodes": NODES,
        "epsilon": EPSILON,
        "delta": DELTA,
        "severity": SEVERITY,
    }

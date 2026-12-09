"""KnightLife accuracy aggregation (Phase 9B).

ACCURACY_METHODOLOGY_VERSION = knightlife.accuracy.v1

Move-level accuracy uses a Lichess-inspired logistic on expected-score loss
expressed in percentage points (gap * 100). This is NOT a claim of Lichess
or Chess.com CAPS2 equivalence.

  win_chance_lost_pp = expected_score_loss * 100
  move_accuracy = clamp(0, 100, A * exp(-B * win_chance_lost_pp) - C)

Game-level accuracy is the arithmetic mean of included move accuracies per side.

Excluded from the mean (still reported in coverage):
  - unclassified moves (insufficient evidence)
  - only-legal moves (non-decisions)
  - terminal / no-played-move rows

Book moves are INCLUDED with their computed accuracy (book membership does not
inflate scores). Mate and theoretical outcomes flow through expected_score via
policy.score_to_mover_cp (mate → ±MATE_CP).
"""
from __future__ import annotations

import math
from typing import Any

from .classify import MoveClassification
from .methodology import ACCURACY_A, ACCURACY_B, ACCURACY_C, ACCURACY_METHODOLOGY_VERSION


def move_accuracy(expected_score_loss: float | None) -> float | None:
    if expected_score_loss is None:
        return None
    gap = max(0.0, float(expected_score_loss))
    raw = ACCURACY_A * math.exp(-ACCURACY_B * (gap * 100.0)) - ACCURACY_C
    return round(max(0.0, min(100.0, raw)), 2)


def _side_for_ply(ply: int, side_to_move: str) -> str:
    # Classification is attached to the parent ply (side about to move / mover).
    return side_to_move


def aggregate_accuracy(
    classifications: dict[int, MoveClassification],
    *,
    side_to_move_by_ply: dict[int, str],
) -> dict[str, Any]:
    per_move: list[dict[str, Any]] = []
    buckets: dict[str, list[float]] = {"white": [], "black": []}
    excluded = {"white": [], "black": []}
    mean_es_loss: dict[str, list[float]] = {"white": [], "black": []}
    mean_cp_loss: dict[str, list[float]] = {"white": [], "black": []}

    for ply in sorted(classifications):
        c = classifications[ply]
        side = _side_for_ply(ply, side_to_move_by_ply.get(ply, "white"))
        acc = move_accuracy(c.expected_score_loss)
        only_legal = bool(c.forcedness and c.forcedness.get("only_legal"))
        include = (
            c.primary != "unclassified"
            and acc is not None
            and not only_legal
        )
        reason = None
        if c.primary == "unclassified":
            reason = "unclassified"
        elif only_legal:
            reason = "only_legal"
        elif acc is None:
            reason = "no_expected_score_loss"

        row = {
            "ply": ply,
            "side": side,
            "accuracy": acc,
            "included": include,
            "exclude_reason": reason,
            "expected_score_loss": c.expected_score_loss,
            "cp_loss_estimate": c.cp_loss_estimate,
            "primary": c.primary,
        }
        per_move.append(row)
        if include and acc is not None:
            buckets[side].append(acc)
            if c.expected_score_loss is not None:
                mean_es_loss[side].append(c.expected_score_loss)
            if c.cp_loss_estimate is not None:
                mean_cp_loss[side].append(float(c.cp_loss_estimate))
        else:
            excluded[side].append(ply)

    def _mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 2) if xs else None

    def side_block(side: str) -> dict[str, Any]:
        vals = buckets[side]
        n_excl = len(excluded[side])
        n_inc = len(vals)
        total = n_inc + n_excl
        coverage_ratio = (n_inc / total) if total else None
        # Require a usable sample: at least 3 included moves, or ≥50% coverage with ≥1.
        sufficient = n_inc >= 3 or (n_inc >= 1 and coverage_ratio is not None and coverage_ratio >= 0.5)
        return {
            "accuracy": _mean(vals) if sufficient else None,
            "accuracy_raw_mean": _mean(vals),
            "moves_included": n_inc,
            "moves_excluded": n_excl,
            "excluded_plies": excluded[side],
            "mean_expected_score_loss": _mean(mean_es_loss[side]),
            "mean_cp_loss": _mean(mean_cp_loss[side]),
            "coverage_ratio": round(coverage_ratio, 4) if coverage_ratio is not None else None,
            "sufficient": sufficient,
            "suppressed_reason": None if sufficient else "insufficient_coverage",
        }

    white = side_block("white")
    black = side_block("black")
    return {
        "methodology_version": ACCURACY_METHODOLOGY_VERSION,
        "formula": "clamp(0,100, A*exp(-B*(expected_score_loss*100))-C)",
        "constants": {"A": ACCURACY_A, "B": ACCURACY_B, "C": ACCURACY_C},
        "white": white,
        "black": black,
        "per_move": per_move,
        "coverage": {
            "classified_included": len(buckets["white"]) + len(buckets["black"]),
            "excluded": len(excluded["white"]) + len(excluded["black"]),
        },
        "limitations": [
            "Not Chess.com CAPS2",
            "Not Lichess accuracy (similar logistic shape on EP loss only)",
            "Forced only-legal moves excluded as non-decisions",
            "Unclassified moves excluded",
        ],
    }

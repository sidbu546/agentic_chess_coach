"""Accuracy methodology validation (knightlife.accuracy.v1)."""
from __future__ import annotations

import math

from chess_service.game_analysis.accuracy import aggregate_accuracy, move_accuracy
from chess_service.game_analysis.classify import MoveClassification
from chess_service.game_analysis.methodology import ACCURACY_A, ACCURACY_B, ACCURACY_C


def test_monotonic_decreasing_and_bounds():
    prev = 100.0
    for gap in [0.0, 0.02, 0.05, 0.10, 0.20, 0.40, 1.0]:
        a = move_accuracy(gap)
        assert a is not None
        assert 0.0 <= a <= 100.0
        assert a <= prev + 1e-9
        prev = a
    assert move_accuracy(0.0) == 100.0


def test_formula_matches_constants():
    gap = 0.1
    expected = max(0.0, min(100.0, ACCURACY_A * math.exp(-ACCURACY_B * (gap * 100.0)) - ACCURACY_C))
    assert move_accuracy(gap) == round(expected, 2)


def test_effectively_equal_near_perfect():
    # Tiny EP loss still high accuracy
    assert move_accuracy(0.01) is not None and move_accuracy(0.01) > 90


def test_aggregation_excludes_and_suppresses_low_coverage():
    classes = {
        0: MoveClassification(0, "best", "best", "BEST", 0.0, 0, forcedness={"only_legal": False}),
        1: MoveClassification(1, "unclassified", None, None, None, None, forcedness={"only_legal": False}),
        2: MoveClassification(2, "best", "best", "BEST", 0.0, 0, forcedness={"only_legal": True}),
    }
    # Only one included white move → insufficient unless coverage ≥50%
    # white: ply0 included, ply2 excluded only_legal → 1/2 = 50% → sufficient
    sides = {0: "white", 1: "black", 2: "white"}
    agg = aggregate_accuracy(classes, side_to_move_by_ply=sides)
    assert agg["white"]["moves_included"] == 1
    assert agg["white"]["sufficient"] is True  # 50% coverage
    assert agg["black"]["sufficient"] is False  # unclassified only
    assert agg["black"]["accuracy"] is None
    assert agg["black"]["suppressed_reason"] == "insufficient_coverage"

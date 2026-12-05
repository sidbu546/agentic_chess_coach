"""Unit tests for review_move ε/δ gates (no engine)."""
from __future__ import annotations

from chess_service.skills import policy


def test_expected_score_symmetric_at_zero():
    assert abs(policy.expected_score(0) - 0.5) < 1e-9


def test_classify_best():
    assert policy.classify_gap(0.0, reviewed_is_best=True) == ("BEST", "NONE")


def test_classify_effectively_equal_below_epsilon():
    v, m = policy.classify_gap(0.010, reviewed_is_best=False)
    assert v == "EFFECTIVELY_EQUAL" and m == "NONE"


def test_classify_equal_conservative_near_epsilon():
    # gap just above epsilon but within BOUNDARY_SLACK → still equal
    v, m = policy.classify_gap(policy.EPSILON + 0.001, reviewed_is_best=False)
    assert v == "EFFECTIVELY_EQUAL"


def test_classify_slight():
    v, m = policy.classify_gap(0.05, reviewed_is_best=False)
    assert v == "SLIGHTLY_WORSE" and m == "SLIGHT_ONLY"


def test_classify_meaningful():
    v, m = policy.classify_gap(0.15, reviewed_is_best=False)
    assert v == "MEANINGFULLY_WORSE" and m == "GRADUAL"


def test_classify_conservative_near_delta():
    # within the conservative band below delta → slight, not meaningful
    v, m = policy.classify_gap(policy.DELTA - policy.BOUNDARY_SLACK - 0.001, reviewed_is_best=False)
    assert v == "SLIGHTLY_WORSE"
    # at/above (delta - slack) → meaningful (anchor pass still decides CONCRETE vs GRADUAL)
    v2, _ = policy.classify_gap(policy.DELTA - policy.BOUNDARY_SLACK + 0.001, reviewed_is_best=False)
    assert v2 == "MEANINGFULLY_WORSE"


def test_gap_from_scores_white_to_move():
    best = {"type": "cp", "value": 200, "pov": "white"}
    worse = {"type": "cp", "value": 0, "pov": "white"}
    g = policy.expected_gap(best, worse, mover_is_white=True)
    assert g > policy.DELTA

"""KnightLife Game Review methodology constants (Phase 9B).

Versioned, deterministic. Does not claim Chess.com CAPS2 or En Croissant parity.
ReviewMove ε/δ remain frozen (policy.EPSILON / policy.DELTA).
"""
from __future__ import annotations

from ..skills.policy import BOUNDARY_SLACK, DELTA, EPSILON, expected_score, score_to_mover_cp

METHODOLOGY_VERSION = "knightlife.game_review.v1.2"
ACCURACY_METHODOLOGY_VERSION = "knightlife.accuracy.v1"

# Ordinary expected-score loss bands (mover POV). Boundaries are exclusive on the
# upper side except Best (exact zero / engine-preferred) and Blunder (open-ended).
# Convention: lower_inclusive <= gap < upper_exclusive, except Blunder: gap >= BLUNDER.
#
# Chess.com published EP bands are a product reference only; our bands are adapted
# to the Phase 3 Lichess-logistic expected_score and frozen ReviewMove ε/δ.
BAND_BEST_MAX = 0.0  # display Best when engine-preferred (see classify)
BAND_EXCELLENT_MAX = 0.02  # (0, 0.02] after Best check; equivalence uses ε
BAND_GOOD_MAX = 0.05
BAND_INACCURACY_MAX = 0.10  # aligns with ReviewMove DELTA
BAND_MISTAKE_MAX = 0.20
# Blunder: gap >= 0.20

# Near classification boundaries, prefer the weaker ordinary label when within slack
# (mirrors ReviewMove BOUNDARY_SLACK conservatism).
ORDINARY_BOUNDARY_SLACK = BOUNDARY_SLACK  # 0.002

# Brilliant (sacrifice-based, conservative)
BRILLIANT_MAX_GAP = EPSILON + BOUNDARY_SLACK  # must be near-best
BRILLIANT_MIN_MATERIAL_CP = 300  # piece (knight/bishop) or more; not a pawn
BRILLIANT_MAX_PRIOR_EXPECTED = 0.92  # not already overwhelmingly winning
BRILLIANT_MIN_AFTER_EXPECTED = 0.35  # resulting position not hopeless for mover

# Great (consequential strong decision)
GREAT_MIN_SECOND_GAP = 0.12  # best vs second-best expected-score gap
GREAT_MAX_PLAYED_GAP = EPSILON + BOUNDARY_SLACK
GREAT_MIN_LEGAL_MOVES = 2
GREAT_MIN_CANDIDATES_COMPARED = 2

# Miss (failed to exploit opponent-created opportunity)
# 9B.1: prior gate raised from 0.10→0.15 and require best to be clearly winning while
# played falls back near equality — prevents cascade false Misses after mutual inaccuracies.
MISS_PRIOR_OPPONENT_MIN_GAP = 0.20  # opponent error at blunder-scale EP loss
MISS_AVAILABLE_ADVANTAGE = 0.20  # best_es >= 0.5 + this
MISS_BEST_MIN_EXPECTED = 0.70  # established winning opportunity for the mover
MISS_PLAYED_MAX_EXPECTED = 0.55  # played fails to keep a clear plus
MISS_FORFEITED_FRACTION = 0.50  # played forfeits ≥50% of available EP gain vs best
MISS_MIN_PLAYED_GAP = 0.10  # played must itself be at least a mistake-scale miss
# Opportunity must be created by the opponent's last move (anti-cascade):
# current best_es − pre-opponent-move es for the mover >= this swing.
MISS_MIN_OPPORTUNITY_SWING = 0.15

# Book: catalog edge required. Book may be primary only while deterioration stays
# below the Inaccuracy gate (BAND_GOOD_MAX). Gap in [0.05, δ) must surface as
# Inaccuracy (or worse), not Book — book membership remains a secondary attribute.
BOOK_HIDE_GAP = BAND_GOOD_MAX  # 0.05; was δ=0.10 in 9B (hid Inaccuracy)

# Accuracy: Lichess-inspired logistic on expected-score loss in percentage points.
# accuracy = clamp(0, 100, A * exp(-B * (gap*100)) - C)
ACCURACY_A = 103.1668
ACCURACY_B = 0.04354
ACCURACY_C = 3.1669

# Eval graph mate display clip (white-relative pawns)
EVAL_GRAPH_MATE_PAWNS = 10.0
EVAL_GRAPH_CP_CLIP = 1000

__all__ = [
    "METHODOLOGY_VERSION",
    "ACCURACY_METHODOLOGY_VERSION",
    "EPSILON",
    "DELTA",
    "BOUNDARY_SLACK",
    "expected_score",
    "score_to_mover_cp",
]

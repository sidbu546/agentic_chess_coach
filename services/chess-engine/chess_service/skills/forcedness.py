"""Light forcedness: is the opponent's strongest reply near-unique?"""
from __future__ import annotations

import chess

from ..engine.pool import EnginePool
from ..engine.search import _request
from ..engine.types import LimitSpec, SearchResult
from .policy import DELTA, EPSILON, expected_gap


def classify_reply_forcedness(
    pool: EnginePool,
    board_after_reviewed: chess.Board,
    limit: LimitSpec,
) -> tuple[str, SearchResult | None]:
    """MultiPV=2 for the side to move after the reviewed move.

    UNIQUE_OR_NEAR_UNIQUE — gap between top-2 replies ≥ delta
    MULTIPLE_STRONG_REPLIES — gap < epsilon
    UNKNOWN — otherwise / insufficient lines
    """
    if board_after_reviewed.is_game_over():
        return "UNIQUE_OR_NEAR_UNIQUE", None
    legal = list(board_after_reviewed.legal_moves)
    if len(legal) <= 1:
        return "UNIQUE_OR_NEAR_UNIQUE", None

    multipv = min(2, len(legal))
    result = pool.search(_request(board_after_reviewed, limit, multipv=multipv))
    if len(result.lines) < 2:
        return "UNIQUE_OR_NEAR_UNIQUE" if result.lines else "UNKNOWN", result

    # Opponent is to move; gap between their best and second-best from their POV.
    opp_is_white = board_after_reviewed.turn == chess.WHITE
    top, second = result.lines[0], result.lines[1]
    gap = expected_gap(top.score_white, second.score_white, opp_is_white)
    if gap >= DELTA:
        return "UNIQUE_OR_NEAR_UNIQUE", result
    if gap < EPSILON:
        return "MULTIPLE_STRONG_REPLIES", result
    return "UNKNOWN", result

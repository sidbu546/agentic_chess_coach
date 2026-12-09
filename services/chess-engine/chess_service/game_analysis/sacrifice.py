"""Deterministic sacrifice screening for Brilliant candidates (Phase 9B).

Does not copy En Croissant or Chess.com source. Uses our material inventory
and inexpensive legal-capture / continuation checks.
"""
from __future__ import annotations

from typing import Any

import chess

from ..rules import material
from .methodology import (
    BRILLIANT_MAX_PRIOR_EXPECTED,
    BRILLIANT_MIN_AFTER_EXPECTED,
    BRILLIANT_MIN_MATERIAL_CP,
    expected_score,
    score_to_mover_cp,
)


def _mover_balance(board: chess.Board, mover_is_white: bool) -> int:
    bal = material.balance(board)  # white-minus-black cp
    return bal if mover_is_white else -bal


def screen_sacrifice(
    board_before: chess.Board,
    move: chess.Move,
    *,
    played_score: dict[str, Any] | None,
    best_score: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return sacrifice evidence for a played move. Never awards Brilliant alone."""
    mover_is_white = board_before.turn == chess.WHITE
    out: dict[str, Any] = {
        "candidate": False,
        "kind": None,
        "material_delta_cp": 0,
        "hanging_after": False,
        "reasons": [],
        "eligible_brilliant_material": False,
    }

    if move not in board_before.legal_moves:
        out["reasons"].append("illegal_move")
        return out

    before_bal = _mover_balance(board_before, mover_is_white)
    after = board_before.copy(stack=False)
    after.push(move)
    after_bal = _mover_balance(after, mover_is_white)
    delta = after_bal - before_bal  # negative ⇒ mover lost nominal material
    out["material_delta_cp"] = delta

    # Ordinary capture that gains material is not a sacrifice.
    if delta >= 0:
        out["kind"] = "non_sacrificial"
        out["reasons"].append("no_net_material_loss")
        return out

    lost = -delta
    # Pawn-only concessions are not piece sacrifices for Brilliant.
    if lost < BRILLIANT_MIN_MATERIAL_CP:
        out["kind"] = "pawn_or_small"
        out["reasons"].append("below_piece_sacrifice_threshold")
        return out

    # Forced recapture / equal exchange: if we captured and lost similar value,
    # treat as exchange unless the moved piece is left hanging without recapture.
    captured = board_before.piece_at(move.to_square)
    moved_piece = board_before.piece_at(move.from_square)
    if captured is not None and moved_piece is not None:
        cap_val = material.NOMINAL_VALUE.get(captured.piece_type, 0)
        mov_val = material.NOMINAL_VALUE.get(moved_piece.piece_type, 0)
        if cap_val >= mov_val and lost <= 100:
            out["kind"] = "exchange"
            out["reasons"].append("equal_or_favorable_capture_exchange")
            return out

    # Opponent can capture the moved piece (or something of value) immediately?
    hanging = False
    if after.is_attacked_by(not after.turn, move.to_square):
        hanging = True
    out["hanging_after"] = hanging

    # If not hanging and we merely traded, skip.
    if not hanging and captured is not None:
        # Temporary tactical concession without leave-en-prise — weak sacrifice signal.
        out["kind"] = "temporary_or_forced"
        out["reasons"].append("material_lost_but_piece_not_en_prise")
        # Still allow candidate if we gave a piece for a pawn or less.
        if lost >= BRILLIANT_MIN_MATERIAL_CP and (captured is None or material.NOMINAL_VALUE.get(captured.piece_type, 0) < 300):
            out["candidate"] = True
            out["eligible_brilliant_material"] = True
            out["kind"] = "piece_for_less"
        return out

    if hanging and lost >= BRILLIANT_MIN_MATERIAL_CP:
        out["candidate"] = True
        out["eligible_brilliant_material"] = True
        out["kind"] = "hanging_piece_sacrifice"
        out["reasons"].append("moved_piece_en_prise_after_material_loss")
    elif lost >= BRILLIANT_MIN_MATERIAL_CP:
        out["candidate"] = True
        out["eligible_brilliant_material"] = True
        out["kind"] = "material_concession"
        out["reasons"].append("net_piece_value_conceded")

    # Position viability / not already winning filters (score-based).
    if best_score is not None:
        prior_cp = score_to_mover_cp(best_score, mover_is_white)
        prior_es = expected_score(prior_cp)
        out["prior_expected"] = prior_es
        if prior_es >= BRILLIANT_MAX_PRIOR_EXPECTED:
            out["candidate"] = False
            out["reasons"].append("already_overwhelmingly_winning")
    if played_score is not None:
        after_cp = score_to_mover_cp(played_score, mover_is_white)
        after_es = expected_score(after_cp)
        out["after_expected"] = after_es
        if after_es < BRILLIANT_MIN_AFTER_EXPECTED:
            out["candidate"] = False
            out["reasons"].append("resulting_position_not_viable")

    return out

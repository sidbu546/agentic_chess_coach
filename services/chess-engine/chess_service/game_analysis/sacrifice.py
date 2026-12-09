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
    opponent = not board_before.turn
    after = board_before.copy(stack=False)
    after.push(move)
    after_bal = _mover_balance(after, mover_is_white)
    delta = after_bal - before_bal  # negative ⇒ mover lost nominal material on this ply
    out["material_delta_cp"] = delta

    captured = board_before.piece_at(move.to_square)
    moved_piece = board_before.piece_at(move.from_square)
    cap_val = material.NOMINAL_VALUE.get(captured.piece_type, 0) if captured else 0
    mov_val = material.NOMINAL_VALUE.get(moved_piece.piece_type, 0) if moved_piece else 0

    # Opponent (side that moves next) can capture the moved piece immediately?
    # Must use pre-push opponent color — after.push flips turn.
    hanging = after.is_attacked_by(opponent, move.to_square)
    out["hanging_after"] = hanging

    # Immediate inventory loss, or hanging gift: piece left en prise without adequate capture.
    # 300cp threshold is NOMINAL material inventory (knight/bishop+), not engine eval.
    immediate_lost = max(0, -delta)
    hanging_exposure = mov_val if (hanging and captured is None) else 0
    if hanging and captured is not None and mov_val > cap_val:
        hanging_exposure = max(hanging_exposure, mov_val - cap_val)
    lost = max(immediate_lost, hanging_exposure)
    out["effective_material_risk_cp"] = lost

    # Ordinary capture that gains material and is not a hanging under-compensation.
    if delta >= 0 and hanging_exposure < BRILLIANT_MIN_MATERIAL_CP and not (
        hanging and moved_piece and moved_piece.piece_type in (chess.ROOK, chess.QUEEN) and captured
        and captured.piece_type in (chess.KNIGHT, chess.BISHOP) and (mov_val - cap_val) >= 200
    ):
        if delta > 0 or not hanging:
            out["kind"] = "non_sacrificial"
            out["reasons"].append("no_net_material_loss")
            return out

    # Exchange sacrifice: rook/queen for a minor (nominal net ≈200) while en prise.
    is_exchange_sac = (
        moved_piece is not None
        and moved_piece.piece_type in (chess.ROOK, chess.QUEEN)
        and captured is not None
        and captured.piece_type in (chess.KNIGHT, chess.BISHOP)
        and (mov_val - cap_val) >= 200
        and hanging
    )

    # Pawn-only / sub-piece concessions are not Brilliant material (unless exchange sac).
    if lost < BRILLIANT_MIN_MATERIAL_CP and not is_exchange_sac:
        out["kind"] = "pawn_or_small"
        out["reasons"].append("below_piece_sacrifice_threshold")
        return out

    # Ordinary equal/favorable capture-exchanges (e.g. QxQ, NxN).
    if captured is not None and moved_piece is not None:
        if cap_val >= mov_val and immediate_lost <= 100 and not hanging:
            out["kind"] = "exchange"
            out["reasons"].append("equal_or_favorable_capture_exchange")
            return out
        if cap_val >= mov_val and immediate_lost <= 100 and hanging and mov_val == cap_val:
            # Equal trade leaving the capturing piece en prise is still an exchange, not a sac gift.
            out["kind"] = "exchange"
            out["reasons"].append("equal_or_favorable_capture_exchange")
            return out

    # Not en prise after a capture with inventory loss: temporary/tactical unless piece-for-less.
    if not hanging and captured is not None and not is_exchange_sac:
        out["kind"] = "temporary_or_forced"
        out["reasons"].append("material_lost_but_piece_not_en_prise")
        if immediate_lost >= BRILLIANT_MIN_MATERIAL_CP and cap_val < 300:
            out["candidate"] = True
            out["eligible_brilliant_material"] = True
            out["kind"] = "piece_for_less"
        return out

    if is_exchange_sac:
        out["candidate"] = True
        out["eligible_brilliant_material"] = True
        out["kind"] = "exchange_sacrifice"
        out["reasons"].append("rook_or_queen_for_minor_en_prise")
    elif hanging and lost >= BRILLIANT_MIN_MATERIAL_CP:
        out["candidate"] = True
        out["eligible_brilliant_material"] = True
        out["kind"] = "hanging_piece_sacrifice"
        out["reasons"].append("moved_piece_en_prise_material_risk")
    elif immediate_lost >= BRILLIANT_MIN_MATERIAL_CP:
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

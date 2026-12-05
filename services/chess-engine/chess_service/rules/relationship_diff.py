"""Before/after relationship comparison after a legal move (Phase 6D.2).

Records factual changes. Does not infer that a change caused an engine advantage.
"""
from __future__ import annotations

from typing import Any

import chess

from . import material
from .mobility import piece_mobility, mobility_wire
from .relations import alignments, hanging_pieces, attacked_squares
from .status import game_status
from .structure import structure_snapshot


def _hanging_keys(board: chess.Board) -> set[str]:
    return {f"{chess.square_name(h.piece.square)}:{chess.piece_name(h.piece.piece_type)}" for h in hanging_pieces(board)}


def _pin_keys(board: chess.Board) -> set[str]:
    out = set()
    for aln in alignments(board):
        if not aln.shields_own_piece:
            continue
        kind = "absolute" if aln.is_absolute_pin else "relative"
        out.add(
            f"{kind}:{chess.square_name(aln.slider.square)}->"
            f"{chess.square_name(aln.front.square)}->"
            f"{chess.square_name(aln.behind.square)}"
        )
    return out


def _check_info(board: chess.Board) -> dict:
    st = game_status(board)
    return {
        "in_check": st.in_check,
        "state": st.state,
        "side_to_move": "white" if board.turn else "black",
    }


def snapshot_relationships(board: chess.Board, focus: set[chess.Square] | None = None) -> dict[str, Any]:
    hanging = sorted(_hanging_keys(board))
    pins = sorted(_pin_keys(board))
    mobility = []
    squares = focus if focus else set()
    if not squares:
        # Light default: occupied non-king pieces with few legal moves or hanging.
        for h in hanging_pieces(board):
            squares.add(h.piece.square)
        for aln in alignments(board):
            if aln.shields_own_piece:
                squares.add(aln.front.square)
    for sq in sorted(squares):
        fact = piece_mobility(board, sq)
        if fact:
            mobility.append(mobility_wire(fact))
    return {
        "hanging": hanging,
        "pins": pins,
        "check": _check_info(board),
        "material_summary": material.imbalance_summary(board),
        "balance_cp": material.balance(board),
        "mobility_focus": mobility,
        "structure": structure_snapshot(board),
    }


def relationship_diff(before: chess.Board, after: chess.Board, focus: set[chess.Square] | None = None) -> dict[str, Any]:
    """Factual delta after a legal push. Causality is not implied."""
    b = snapshot_relationships(before, focus)
    a = snapshot_relationships(after, focus)
    new_hanging = sorted(set(a["hanging"]) - set(b["hanging"]))
    resolved_hanging = sorted(set(b["hanging"]) - set(a["hanging"]))
    new_pins = sorted(set(a["pins"]) - set(b["pins"]))
    resolved_pins = sorted(set(b["pins"]) - set(a["pins"]))
    # Newly opened geometric attacks from the mover's destination.
    opened_attacks: list[str] = []
    if before.move_stack or True:
        # Caller should push only once; inspect last move on `after` if present.
        if after.move_stack:
            mv = after.peek()
            # Attacks available to the moved piece after the move.
            for sq in attacked_squares(after, mv.to_square):
                target = after.piece_at(sq)
                if target and target.color != after.piece_at(mv.to_square).color:
                    # Was this square not attacked by that piece before (piece wasn't there)?
                    opened_attacks.append(chess.square_name(sq))
    return {
        "before": b,
        "after": a,
        "new_hanging": new_hanging,
        "resolved_hanging": resolved_hanging,
        "new_pins": new_pins,
        "resolved_pins": resolved_pins,
        "check_before": b["check"],
        "check_after": a["check"],
        "material_delta_cp": a["balance_cp"] - b["balance_cp"],
        "opened_attacks_by_moved_piece": opened_attacks,
        "structure_before": b.get("structure"),
        "structure_after": a.get("structure"),
        "caution": (
            "Relationship differences are factual observations after a legal move. "
            "They do not by themselves prove why a move is preferred by the engine "
            "or establish a unique strategic cause."
        ),
    }

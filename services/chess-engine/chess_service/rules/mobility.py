"""Piece mobility and restriction facts (deterministic Core; Phase 6D.2).

Distinguishes geometric attack counts from legal move availability.
Does not by itself establish that a piece is trapped.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess

from .relations import Placed, placed


@dataclass(frozen=True)
class MobilityFact:
    piece: Placed
    geometric_attacks: int
    legal_moves: int
    legal_captures: int
    legal_quiet: int
    absolute_pin: bool


def piece_mobility(board: chess.Board, square: chess.Square) -> MobilityFact | None:
    piece = board.piece_at(square)
    if piece is None:
        return None
    p = placed(board, square)
    geo = len(board.attacks(square))
    legal = [m for m in board.legal_moves if m.from_square == square]
    captures = [m for m in legal if board.is_capture(m)]
    return MobilityFact(
        piece=p,
        geometric_attacks=geo,
        legal_moves=len(legal),
        legal_captures=len(captures),
        legal_quiet=len(legal) - len(captures),
        absolute_pin=board.is_pinned(piece.color, square),
    )


def legal_moves_from(board: chess.Board, square: chess.Square) -> list[chess.Move]:
    return [m for m in board.legal_moves if m.from_square == square]


def mobility_wire(fact: MobilityFact) -> dict:
    return {
        "square": chess.square_name(fact.piece.square),
        "type": chess.piece_name(fact.piece.piece_type),
        "color": "white" if fact.piece.color else "black",
        "geometric_attacks": fact.geometric_attacks,
        "legal_moves": fact.legal_moves,
        "legal_captures": fact.legal_captures,
        "legal_quiet": fact.legal_quiet,
        "absolute_pin": fact.absolute_pin,
    }

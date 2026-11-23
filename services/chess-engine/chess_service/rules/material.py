"""Material: piece counts and the nominal balance."""
from __future__ import annotations

import chess

# Nominal values in centipawns. A counting convention, not an evaluation.
NOMINAL_VALUE = {
    chess.PAWN: 100,
    chess.KNIGHT: 300,
    chess.BISHOP: 300,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}

COUNTED_PIECES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def counts(board: chess.Board, color: chess.Color) -> dict[chess.PieceType, int]:
    return {piece_type: len(board.pieces(piece_type, color)) for piece_type in COUNTED_PIECES}


def balance(board: chess.Board) -> int:
    """White's nominal material minus Black's, in centipawns."""
    return sum(
        value * (len(board.pieces(piece_type, chess.WHITE)) - len(board.pieces(piece_type, chess.BLACK)))
        for piece_type, value in NOMINAL_VALUE.items()
    )

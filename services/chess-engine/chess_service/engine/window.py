"""History window sent to Stockfish and used as the cache identity.

Principle: the key is exactly what the engine receives. History before the last
capture or pawn move cannot affect repetition or the fifty-move clock, so it is
cut away. Positions that still differ in the remaining window stay distinct.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class AnalysisWindow:
    """FEN after the last irreversible move, plus the UCI moves played since."""

    fen: str
    moves: tuple[str, ...]

    def board(self) -> chess.Board:
        board = chess.Board(self.fen)
        for uci in self.moves:
            board.push_uci(uci)
        return board


def is_irreversible(board: chess.Board, move: chess.Move) -> bool:
    """Capture or pawn move: resets the halfmove clock and clears prior repetitions."""
    return board.is_capture(move) or board.piece_type_at(move.from_square) == chess.PAWN


def analysis_window(board: chess.Board) -> AnalysisWindow:
    """The shortest history-preserving prefix that Stockfish must see.

    Walks from the root. After each irreversible move the window restarts at the
    position that move produces. Bare FENs (no move stack) keep their own FEN,
    including a non-zero halfmove clock, and are not merged with historically
    reconstructed equivalents.
    """
    root = board.root()
    played = list(board.move_stack)
    if not played:
        return AnalysisWindow(board.fen(), ())

    cursor = root.copy(stack=False)
    cut = 0
    for index, move in enumerate(played):
        if is_irreversible(cursor, move):
            cut = index + 1
        cursor.push(move)

    start = root.copy(stack=False)
    for move in played[:cut]:
        start.push(move)
    # stack=False so the engine protocol sends `position fen <start>` + remaining moves,
    # not the whole game from the original root.
    start_fen = chess.Board(start.fen()).fen()
    return AnalysisWindow(start_fen, tuple(move.uci() for move in played[cut:]))

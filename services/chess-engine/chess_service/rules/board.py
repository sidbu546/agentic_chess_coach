"""Exact board state: a start FEN plus the moves played from it."""
from __future__ import annotations

from collections.abc import Sequence

import chess

STARTING_FEN = chess.STARTING_FEN


class InvalidFen(ValueError):
    """The start FEN cannot be parsed or is not a legal chess position."""


class IllegalHistoryMove(ValueError):
    """A move in the history is not legal in the position it is played from."""

    def __init__(self, index: int, move: str):
        super().__init__(f"Move {index + 1} ({move}) is not legal in its position")
        self.index = index
        self.move = move


def parse_uci(text: str) -> chess.Move | None:
    """A move from UCI text, or None when the text is not UCI. Says nothing about legality."""
    try:
        return chess.Move.from_uci(text)
    except ValueError:
        return None


def is_legal(board: chess.Board, move: chess.Move | None) -> bool:
    """Whether `move` can be played now. A null move is never legal."""
    return bool(move) and move in board.legal_moves


def build_board(start_fen: str | None = None, moves: Sequence[str] = ()) -> chess.Board:
    """The board after `moves` from `start_fen`, with its full move stack.

    The history matters: repetition can only be detected when it is present.
    """
    try:
        board = chess.Board(STARTING_FEN if start_fen is None else start_fen)
    except ValueError as exc:
        raise InvalidFen(f"Invalid start_fen: {exc}") from exc
    if not board.is_valid():
        raise InvalidFen(f"start_fen is not a legal chess position ({board.status()!r})")
    for index, uci in enumerate(moves):
        move = parse_uci(uci)
        if not is_legal(board, move):
            raise IllegalHistoryMove(index, uci)
        board.push(move)
    return board


def history(board: chess.Board) -> tuple[str, list[str]]:
    """The (start FEN, UCI moves) pair that rebuilds `board`, repetition state included."""
    return board.root().fen(), [move.uci() for move in board.move_stack]

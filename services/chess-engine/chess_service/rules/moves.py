"""Move legality: what may actually be played now, in UCI or SAN."""
from __future__ import annotations

import re
from dataclasses import dataclass

import chess

from .board import is_legal, parse_uci
from .relations import Alignment, absolute_pins

GAME_OVER = "game_over"
UNPARSEABLE_MOVE = "unparseable_move"
ILLEGAL_MOVE = "illegal_move"

_SAN_SHAPE = re.compile(r"(O-O(-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](=[QRBN])?)[+#]?")


def san(board: chess.Board, move: chess.Move) -> str:
    """Standard algebraic notation for a legal `move`, with check and mate marks."""
    return board.san(move)


def sorted_legal_moves(board: chess.Board, from_square: chess.Square | None = None) -> list[chess.Move]:
    """Legal moves for the side to move, ordered by UCI text."""
    moves = (move for move in board.legal_moves if from_square is None or move.from_square == from_square)
    return sorted(moves, key=chess.Move.uci)


def looks_like_san(text: str) -> bool:
    """Whether `text` has the shape of a SAN move, legal or not."""
    return _SAN_SHAPE.fullmatch(text) is not None


@dataclass(frozen=True)
class MoveCheck:
    """The result of checking one move against a position.

    `problem` is None when the move is legal. `move` is set whenever the text could
    be read as a move, legal or not.
    """

    move: chess.Move | None
    problem: str | None

    @property
    def legal(self) -> bool:
        return self.problem is None


def check_move(board: chess.Board, text: str, notation: str = "uci") -> MoveCheck:
    """Check `text` as a move in `board`'s position. Does not change the board."""
    if board.is_game_over():
        return MoveCheck(None, GAME_OVER)
    if notation == "san":
        try:
            move = board.parse_san(text)
        except ValueError:
            # python-chess raises for garbage, for illegal moves and for ambiguous
            # SAN alike. Text shaped like SAN is reported as an illegal move.
            return MoveCheck(None, ILLEGAL_MOVE if looks_like_san(text) else UNPARSEABLE_MOVE)
    else:
        move = parse_uci(text)
        if move is None:
            return MoveCheck(None, UNPARSEABLE_MOVE)
    if not is_legal(board, move):
        return MoveCheck(move, ILLEGAL_MOVE)
    return MoveCheck(canonical(board, move), None)


def canonical(board: chess.Board, move: chess.Move) -> chess.Move:
    """A legal move as the move generator spells it.

    python-chess also accepts castling written as "king takes own rook" (e1h1).
    The board records such a move as e1g1, so that is the spelling returned here.
    """
    if board.is_castling(move):
        kingside = board.is_kingside_castling(move)
        for castling in board.generate_castling_moves():
            if board.is_kingside_castling(castling) == kingside:
                return castling
    return move


def absolute_pins_on(board: chess.Board, square: chess.Square) -> list[Alignment]:
    """Absolute pins on the piece standing on `square`."""
    return [pin for pin in absolute_pins(board) if pin.front.square == square]

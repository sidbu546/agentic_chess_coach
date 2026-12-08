"""Relations between pieces, computed from the board alone.

Three different things are kept apart on purpose:

- geometric attack: a piece's movement pattern reaches a square. Pins are ignored
  and whose turn it is does not matter (`attacked_squares`, `attackers`).
- alignment: a slider with two pieces behind each other on one of its rays
  (`Alignment`). Pure geometry.
- legality: what may actually be played now. That lives in `rules.moves`.

Nothing here says what would happen if a piece moved or was captured. An alignment
is not a claim that the piece in front "cannot" or "should not" move; only the
absolute pin has a consequence, and that consequence is a rule of chess.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import chess

_ROOK_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_BISHOP_DIRECTIONS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
SLIDER_DIRECTIONS = {
    chess.ROOK: _ROOK_DIRECTIONS,
    chess.BISHOP: _BISHOP_DIRECTIONS,
    chess.QUEEN: _ROOK_DIRECTIONS + _BISHOP_DIRECTIONS,
}


@dataclass(frozen=True)
class Placed:
    """A piece standing on a square."""

    square: chess.Square
    piece_type: chess.PieceType
    color: chess.Color


def placed(board: chess.Board, square: chess.Square) -> Placed:
    piece = board.piece_at(square)
    if piece is None:
        raise ValueError(f"no piece on {chess.square_name(square)}")
    return Placed(square, piece.piece_type, piece.color)


def occupied_squares(board: chess.Board) -> list[chess.Square]:
    """Occupied squares from h8 down to a1.

    This is the order python-chess's `piece_map()` uses and the order the contract
    reference lists relations in; it is spelled out here so output order does not
    depend on a library detail.
    """
    return sorted(chess.SquareSet(board.occupied), reverse=True)


# ---------------------------------------------------------------- geometric attacks

def attacked_squares(board: chess.Board, square: chess.Square) -> list[chess.Square]:
    """Squares the piece on `square` attacks by its movement pattern (pins ignored)."""
    return sorted(board.attacks(square))


def attackers(board: chess.Board, color: chess.Color, square: chess.Square) -> list[chess.Square]:
    """Squares of `color`'s pieces that geometrically attack `square` (pins ignored)."""
    return sorted(board.attackers(color, square))


def checkers(board: chess.Board) -> list[chess.Square]:
    """Squares of the pieces giving check to the side to move."""
    return sorted(board.checkers())


def unpinned_attackers(board: chess.Board, color: chess.Color, square: chess.Square) -> list[chess.Square]:
    """Geometric attackers of `square`, minus those an absolute pin stops from going there.

    A piece pinned to its own king still counts when `square` lies on the pin line,
    because it can move along that line. Whose turn it is and checks are not
    considered, so this is narrower than "geometric attack" but is not legality.
    """
    return [
        attacker for attacker in attackers(board, color, square)
        if not board.is_pinned(color, attacker) or square in board.pin(color, attacker)
    ]


# ---------------------------------------------------------------- alignments

@dataclass(frozen=True)
class Alignment:
    """A slider and the first two pieces along one of its rays.

    `squares` runs from the slider to `behind`, both included.
    """

    slider: Placed
    front: Placed
    behind: Placed
    squares: tuple[chess.Square, ...]

    @property
    def shields_own_piece(self) -> bool:
        """An enemy slider looks through `front` at another piece of `front`'s side.

        The king cannot be the piece in front: that is a check, not a shield.
        """
        return (
            self.front.color != self.slider.color
            and self.behind.color == self.front.color
            and self.front.piece_type != chess.KING
        )

    @property
    def is_absolute_pin(self) -> bool:
        """`front` shields its own king, so the rules forbid it to leave the line."""
        return self.shields_own_piece and self.behind.piece_type == chess.KING

    @property
    def masks_enemy_piece(self) -> bool:
        """The slider's own piece stands between it and an enemy piece."""
        return self.front.color == self.slider.color and self.behind.color != self.slider.color


def _ray(square: chess.Square, file_step: int, rank_step: int) -> Iterator[chess.Square]:
    file = chess.square_file(square) + file_step
    rank = chess.square_rank(square) + rank_step
    while 0 <= file < 8 and 0 <= rank < 8:
        yield chess.square(file, rank)
        file, rank = file + file_step, rank + rank_step


def alignments(board: chess.Board) -> list[Alignment]:
    """Every slider ray that has at least two pieces on it, of either colour.

    Ordered by slider square (h8 down to a1), then by direction.
    """
    found = []
    for square in occupied_squares(board):
        slider = placed(board, square)
        for file_step, rank_step in SLIDER_DIRECTIONS.get(slider.piece_type, ()):
            hits: list[chess.Square] = []
            walked = [square]
            for target in _ray(square, file_step, rank_step):
                walked.append(target)
                if board.piece_at(target) is not None:
                    hits.append(target)
                    if len(hits) == 2:
                        break
            if len(hits) == 2:
                found.append(Alignment(slider, placed(board, hits[0]), placed(board, hits[1]), tuple(walked)))
    return found


def absolute_pins(board: chess.Board) -> list[Alignment]:
    return [alignment for alignment in alignments(board) if alignment.is_absolute_pin]


# ---------------------------------------------------------------- attacked and undefended

@dataclass(frozen=True)
class Hanging:
    """A non-king piece with at least one unpinned attacker and no unpinned defender.

    A statement about who attacks and defends the square right now. It does not say
    that capturing the piece wins material.
    """

    piece: Placed
    attackers: tuple[Placed, ...]


def hanging_pieces(board: chess.Board) -> list[Hanging]:
    found = []
    for square in occupied_squares(board):
        piece = placed(board, square)
        if piece.piece_type == chess.KING:
            continue
        attacking = unpinned_attackers(board, not piece.color, square)
        if attacking and not unpinned_attackers(board, piece.color, square):
            found.append(Hanging(piece, tuple(placed(board, attacker) for attacker in attacking)))
    return found

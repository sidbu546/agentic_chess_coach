"""Pawn structure and other static features of the piece placement."""
from __future__ import annotations

from dataclasses import dataclass

import chess


def pawn_files(board: chess.Board, color: chess.Color) -> list[int]:
    """The file index (0 = a) of every pawn of `color`, one entry per pawn."""
    return [chess.square_file(square) for square in board.pieces(chess.PAWN, color)]


@dataclass(frozen=True)
class FilePawns:
    """Which sides have pawns on a file."""

    file: int
    white: bool
    black: bool

    @property
    def is_open(self) -> bool:
        return not self.white and not self.black

    @property
    def semi_open_for(self) -> chess.Color | None:
        """The side with no pawn on a file that the other side does have a pawn on."""
        if self.white == self.black:
            return None
        return chess.BLACK if self.white else chess.WHITE


def file_pawns(board: chess.Board) -> list[FilePawns]:
    """Pawn presence for the files a to h, in that order."""
    white, black = set(pawn_files(board, chess.WHITE)), set(pawn_files(board, chess.BLACK))
    return [FilePawns(file, file in white, file in black) for file in range(8)]


def has_bishop_pair(board: chess.Board, color: chess.Color) -> bool:
    """Bishops on both light and dark squares."""
    bishops = board.pieces(chess.BISHOP, color)
    return bool(bishops & chess.BB_LIGHT_SQUARES) and bool(bishops & chess.BB_DARK_SQUARES)


def pawns_on_file(board: chess.Board, color: chess.Color, file: int) -> int:
    return pawn_files(board, color).count(file)


def is_pawn(board: chess.Board, square: chess.Square) -> bool:
    piece = board.piece_at(square)
    return piece is not None and piece.piece_type == chess.PAWN


def _adjacent_files(file: int) -> set[int]:
    return {file - 1, file + 1} & set(range(8))


def is_isolated_pawn(board: chess.Board, square: chess.Square) -> bool:
    """The pawn on `square` has no friendly pawn on an adjacent file."""
    pawn = board.piece_at(square)
    return not (_adjacent_files(chess.square_file(square)) & set(pawn_files(board, pawn.color)))


def passed_pawn_blockers(board: chess.Board, square: chess.Square) -> list[chess.Square]:
    """Enemy pawns ahead of the pawn on `square`, on its own or an adjacent file.

    The pawn is passed exactly when this is empty.
    """
    pawn = board.piece_at(square)
    file, rank = chess.square_file(square), chess.square_rank(square)
    files = _adjacent_files(file) | {file}
    return [
        enemy for enemy in board.pieces(chess.PAWN, not pawn.color)
        if chess.square_file(enemy) in files
        and (chess.square_rank(enemy) > rank if pawn.color == chess.WHITE else chess.square_rank(enemy) < rank)
    ]

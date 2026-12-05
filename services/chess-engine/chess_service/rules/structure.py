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


def is_passed_pawn(board: chess.Board, square: chess.Square) -> bool:
    piece = board.piece_at(square)
    if piece is None or piece.piece_type != chess.PAWN:
        return False
    return not passed_pawn_blockers(board, square)


def doubled_pawn_files(board: chess.Board, color: chess.Color) -> list[int]:
    """Files where `color` has two or more pawns."""
    return [f for f in range(8) if pawns_on_file(board, color, f) >= 2]


def isolated_pawns(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    return sorted(
        sq for sq in board.pieces(chess.PAWN, color) if is_isolated_pawn(board, sq)
    )


def passed_pawns(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    return sorted(sq for sq in board.pieces(chess.PAWN, color) if is_passed_pawn(board, sq))


def pawn_islands(board: chess.Board, color: chess.Color) -> list[tuple[int, int]]:
    """Contiguous file-groups containing at least one pawn of `color`.

    Returns inclusive (min_file, max_file) pairs. Empty when no pawns.
    """
    files = sorted(set(pawn_files(board, color)))
    if not files:
        return []
    islands: list[tuple[int, int]] = []
    start = prev = files[0]
    for f in files[1:]:
        if f == prev + 1:
            prev = f
            continue
        islands.append((start, prev))
        start = prev = f
    islands.append((start, prev))
    return islands


def queenside_pawn_count(board: chess.Board, color: chess.Color) -> int:
    return sum(1 for sq in board.pieces(chess.PAWN, color) if chess.square_file(sq) <= 3)


def kingside_pawn_count(board: chess.Board, color: chess.Color) -> int:
    return sum(1 for sq in board.pieces(chess.PAWN, color) if chess.square_file(sq) >= 4)


def pawn_majority(board: chess.Board, color: chess.Color) -> dict[str, int | None]:
    """Pawn-count majorities by wing (not an evaluation of quality)."""
    wq, bq = queenside_pawn_count(board, chess.WHITE), queenside_pawn_count(board, chess.BLACK)
    wk, bk = kingside_pawn_count(board, chess.WHITE), kingside_pawn_count(board, chess.BLACK)
    qs = "white" if wq > bq else ("black" if bq > wq else None)
    ks = "white" if wk > bk else ("black" if bk > wk else None)
    if color == chess.WHITE:
        return {"queenside_edge": wq - bq, "kingside_edge": wk - bk, "queenside_ahead": qs, "kingside_ahead": ks}
    return {"queenside_edge": bq - wq, "kingside_edge": bk - wk, "queenside_ahead": qs, "kingside_ahead": ks}


def square_not_attacked_by_enemy_pawn(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
    """True when no enemy pawn attacks `square` (geometry only).

    This is a candidate weak-square / outpost signal for `color`, not proof of strategic weakness.
    """
    enemy = not color
    for pawn_sq in board.pieces(chess.PAWN, enemy):
        if square in board.attacks(pawn_sq):
            return False
    return True


def candidate_outpost_squares(board: chess.Board, color: chess.Color, *, max_n: int = 8) -> list[dict]:
    """Central-ish squares not attacked by enemy pawns that a knight of `color` could occupy.

    Does not prove the outpost is establishable or useful.
    """
    ranks = range(3, 6) if color == chess.WHITE else range(2, 5)
    files = range(2, 6)  # c–f
    out = []
    for f in files:
        for r in ranks:
            sq = chess.square(f, r)
            if not square_not_attacked_by_enemy_pawn(board, sq, color):
                continue
            piece = board.piece_at(sq)
            occupied_by_us = piece is not None and piece.color == color
            out.append(
                {
                    "square": chess.square_name(sq),
                    "empty": piece is None,
                    "occupied_by_side": occupied_by_us,
                    "limitation": "Not pawn-attacked ≠ weak/outpost established or useful",
                }
            )
            if len(out) >= max_n:
                return out
    return out


def undeveloped_minors(board: chess.Board, color: chess.Color) -> list[str]:
    """Minors still on their starting squares (observable development fact, not a full evaluation)."""
    home = {
        chess.WHITE: {chess.KNIGHT: {chess.B1, chess.G1}, chess.BISHOP: {chess.C1, chess.F1}},
        chess.BLACK: {chess.KNIGHT: {chess.B8, chess.G8}, chess.BISHOP: {chess.C8, chess.F8}},
    }
    found = []
    for pt, squares in home[color].items():
        for sq in board.pieces(pt, color):
            if sq in squares:
                found.append(f"{chess.piece_name(pt)}:{chess.square_name(sq)}")
    return found


def structure_snapshot(board: chess.Board) -> dict:
    """Wire-friendly positional structure facts for both sides."""
    def side(color: chess.Color) -> dict:
        return {
            "isolated": [chess.square_name(s) for s in isolated_pawns(board, color)],
            "doubled_files": [chess.FILE_NAMES[f] for f in doubled_pawn_files(board, color)],
            "passed": [chess.square_name(s) for s in passed_pawns(board, color)],
            "islands": [{"from": chess.FILE_NAMES[a], "to": chess.FILE_NAMES[b]} for a, b in pawn_islands(board, color)],
            "majority": pawn_majority(board, color),
            "undeveloped_minors": undeveloped_minors(board, color),
            "candidate_outposts": candidate_outpost_squares(board, color, max_n=4),
        }

    files = []
    for fp in file_pawns(board):
        name = chess.FILE_NAMES[fp.file]
        if fp.is_open:
            files.append({"file": name, "kind": "open"})
        elif fp.semi_open_for is not None:
            files.append({"file": name, "kind": "semi_open", "open_for": "white" if fp.semi_open_for else "black"})
    return {
        "white": side(chess.WHITE),
        "black": side(chess.BLACK),
        "files": files,
        "caution": (
            "These are positional facts / candidate signals. They do not establish strategic importance, "
            "weakness exploitability, or engine preference causality."
        ),
    }

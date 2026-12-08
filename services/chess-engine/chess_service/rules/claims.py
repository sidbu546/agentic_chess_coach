"""Checks for statements about a position that the rules alone can decide.

Each function answers one question exactly and returns a `ClaimCheck`: whether the
statement holds, a short reason, and the relations that back the answer. Statements
that need a search (is this the best move, is there a mate) are not here.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import chess

from . import material, structure
from .board import is_legal, parse_uci
from .moves import absolute_pins_on
from .relations import Alignment, Hanging, hanging_pieces

_COLOR_NAME = {chess.WHITE: "white", chess.BLACK: "black"}


@dataclass(frozen=True)
class ClaimCheck:
    holds: bool
    reason: str
    evidence: tuple[Alignment | Hanging, ...] = ()


def _not(holds: bool) -> str:
    return "" if holds else "not "


# ---------------------------------------------------------------- moves

def legal_move(board: chess.Board, uci: str) -> ClaimCheck:
    """`uci` can be played now. When it cannot, absolute pins on the moving piece are the evidence."""
    move = parse_uci(uci)
    holds = is_legal(board, move)
    pins = () if holds or not move else tuple(absolute_pins_on(board, move.from_square))
    return ClaimCheck(holds, f"{uci} is {_not(holds)}legal", pins)


def legal_line(board: chess.Board, ucis: Sequence[str]) -> ClaimCheck:
    """Every move of the line is legal when played in order."""
    walk = board.copy()
    for index, uci in enumerate(ucis):
        move = parse_uci(uci)
        if not is_legal(walk, move):
            return ClaimCheck(False, f"move {index + 1} ({uci}) is illegal")
        walk.push(move)
    return ClaimCheck(True, f"all {len(ucis)} moves are legal")


# ---------------------------------------------------------------- pieces and relations

def piece_on(board: chess.Board, square: chess.Square, piece_type: chess.PieceType, color: chess.Color) -> ClaimCheck:
    piece = board.piece_at(square)
    holds = piece is not None and piece.piece_type == piece_type and piece.color == color
    actual = "empty" if piece is None else f"{_COLOR_NAME[piece.color]} {chess.piece_name(piece.piece_type)}"
    return ClaimCheck(holds, f"{chess.square_name(square)} holds: {actual}")


def attacks(board: chess.Board, from_square: chess.Square, to_square: chess.Square) -> ClaimCheck:
    """The piece on `from_square` geometrically attacks `to_square` (pins ignored)."""
    origin, target = chess.square_name(from_square), chess.square_name(to_square)
    if board.piece_at(from_square) is None:
        return ClaimCheck(False, f"no piece on {origin}")
    holds = to_square in board.attacks(from_square)
    return ClaimCheck(holds, f"{origin} {'attacks' if holds else 'does not attack'} {target}")


def defends(board: chess.Board, from_square: chess.Square, to_square: chess.Square) -> ClaimCheck:
    """The piece on `from_square` geometrically attacks a piece of its own side on `to_square`."""
    origin, target = chess.square_name(from_square), chess.square_name(to_square)
    defender, defended = board.piece_at(from_square), board.piece_at(to_square)
    if defender is None:
        return ClaimCheck(False, f"no piece on {origin}")
    holds = to_square in board.attacks(from_square) and defended is not None and defended.color == defender.color
    return ClaimCheck(holds, f"{origin} {'defends' if holds else 'does not defend'} {target}")


def hanging(board: chess.Board, square: chess.Square) -> ClaimCheck:
    """The piece on `square` has an unpinned attacker and no unpinned defender."""
    found = tuple(entry for entry in hanging_pieces(board) if entry.piece.square == square)
    return ClaimCheck(bool(found), f"{chess.square_name(square)} is {_not(bool(found))}hanging", found)


def in_check(board: chess.Board, color: chess.Color) -> ClaimCheck:
    """`color` is to move and is in check."""
    holds = board.turn == color and board.is_check()
    return ClaimCheck(holds, f"{_COLOR_NAME[color]} is {_not(holds)}in check")


# ---------------------------------------------------------------- material and structure

def material_balance(board: chess.Board, balance_cp: int) -> ClaimCheck:
    """Nominal material balance (White−Black cp). Reason includes piece-language summary.

    `balance_cp` uses the counting convention (pawn 100, minor 300, rook 500, queen 900).
    It is not a claim that the side is 'N pawns up' in chess-teaching language.
    """
    actual = material.balance(board)
    summary = material.imbalance_summary(board)
    return ClaimCheck(
        actual == balance_cp,
        f"material balance is {actual} cp (White minus Black); {summary}",
    )


def material_piece_delta(
    board: chess.Board, color: chess.Color, piece_type: chess.PieceType, delta: int
) -> ClaimCheck:
    """`color` has `delta` more pieces of `piece_type` than the opponent (White−Black signed for white)."""
    deltas = material.count_deltas(board)
    actual = deltas[piece_type] if color == chess.WHITE else -deltas[piece_type]
    word = chess.piece_name(piece_type)
    return ClaimCheck(
        actual == delta,
        f"{_COLOR_NAME[color]} piece-count delta for {word} is {actual} (claimed {delta})",
    )


def open_file(board: chess.Board, file: int, open_for: chess.Color | None) -> ClaimCheck:
    """`open_for` None: no pawns on the file. A colour: none of its pawns, some of the other side's."""
    pawns = structure.file_pawns(board)[file]
    if open_for is None:
        holds, what = pawns.is_open, "open"
    else:
        holds, what = pawns.semi_open_for == open_for, f"semi-open for {_COLOR_NAME[open_for]}"
    present = ", ".join(name for name, has in (("white", pawns.white), ("black", pawns.black)) if has) or "no"
    return ClaimCheck(holds, f"{chess.FILE_NAMES[file]}-file is {_not(holds)}{what} ({present} pawns on it)")


def bishop_pair(board: chess.Board, color: chess.Color) -> ClaimCheck:
    holds = structure.has_bishop_pair(board, color)
    count = len(board.pieces(chess.BISHOP, color))
    return ClaimCheck(holds, f"{_COLOR_NAME[color]} has {'' if holds else 'not got '}the bishop pair ({count} bishop(s))")


def doubled_pawns(board: chess.Board, color: chess.Color, file: int) -> ClaimCheck:
    count = structure.pawns_on_file(board, color, file)
    return ClaimCheck(count >= 2, f"{_COLOR_NAME[color]} has {count} pawn(s) on the {chess.FILE_NAMES[file]}-file")


def isolated_pawn(board: chess.Board, square: chess.Square) -> ClaimCheck:
    name = chess.square_name(square)
    if not structure.is_pawn(board, square):
        return ClaimCheck(False, f"no pawn on {name}")
    holds = structure.is_isolated_pawn(board, square)
    return ClaimCheck(holds, f"{name} is {_not(holds)}isolated")


def passed_pawn(board: chess.Board, square: chess.Square) -> ClaimCheck:
    name = chess.square_name(square)
    if not structure.is_pawn(board, square):
        return ClaimCheck(False, f"no pawn on {name}")
    blockers = [chess.square_name(blocker) for blocker in structure.passed_pawn_blockers(board, square)]
    stopped = f" (stopped by {', '.join(blockers)})" if blockers else ""
    return ClaimCheck(not blockers, f"{name} is {_not(not blockers)}passed{stopped}")

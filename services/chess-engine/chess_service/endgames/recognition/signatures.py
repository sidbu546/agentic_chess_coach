"""Material signatures for endgame retrieval (color-relative)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import chess

_ORDER = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
_LETTER = {
    chess.QUEEN: "Q",
    chess.ROOK: "R",
    chess.BISHOP: "B",
    chess.KNIGHT: "N",
    chess.PAWN: "P",
}


@dataclass(frozen=True)
class MaterialSignature:
    """Absolute and role-relative material keys. Does not imply a theoretical outcome."""

    piece_count: int
    white_code: str  # e.g. KQR
    black_code: str
    absolute_key: str  # KQRvK
    # Relative to the side with more material (or white if equal): attacker vs defender codes
    attacker_color: str  # white|black|equal
    attacker_code: str
    defender_code: str
    relative_key: str  # e.g. KQvK, KRPvKR
    is_pawnless: bool
    only_kings: bool

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def _side_code(board: chess.Board, color: chess.Color) -> str:
    parts = ["K"]
    for pt in _ORDER:
        parts.append(_LETTER[pt] * len(board.pieces(pt, color)))
    return "".join(parts)


def _material_units(board: chess.Board, color: chess.Color) -> int:
    # Nominal counting for attacker/defender role only (not eval).
    values = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    total = 0
    for pt, v in values.items():
        total += v * len(board.pieces(pt, color))
    return total


def material_signature(board: chess.Board) -> MaterialSignature:
    w = _side_code(board, chess.WHITE)
    b = _side_code(board, chess.BLACK)
    wu = _material_units(board, chess.WHITE)
    bu = _material_units(board, chess.BLACK)
    if wu > bu:
        attacker, defender, att_c, def_c = w, b, "white", "black"
    elif bu > wu:
        attacker, defender, att_c, def_c = b, w, "black", "white"
    else:
        attacker, defender, att_c, def_c = w, b, "equal", "equal"
    pawns = bool(board.pieces(chess.PAWN, chess.WHITE) or board.pieces(chess.PAWN, chess.BLACK))
    only_kings = len(board.piece_map()) == 2
    return MaterialSignature(
        piece_count=len(board.piece_map()),
        white_code=w,
        black_code=b,
        absolute_key=f"{w}v{b}",
        attacker_color=att_c,
        attacker_code=attacker,
        defender_code=defender,
        relative_key=f"{attacker}v{defender}",
        is_pawnless=not pawns,
        only_kings=only_kings,
    )

"""Tablebase eligibility vs geometric validity (Phase 8A)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import chess

# Syzygy standard tables exclude castling rights.
MAX_SYZYGY_PIECES = 7
DEFAULT_LOCAL_PIECE_LIMIT = 5


@dataclass(frozen=True)
class Eligibility:
    geometrically_valid: bool
    piece_count: int
    within_configured_limit: bool
    castling_rights: bool
    has_en_passant: bool
    ep_capture_legal: bool
    syzygy_castling_ineligible: bool
    eligible_for_probe: bool
    reasons: tuple[str, ...] = ()

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def _ep_capture_legal(board: chess.Board) -> bool:
    if board.ep_square is None:
        return False
    for move in board.legal_moves:
        if move.to_square == board.ep_square and board.is_en_passant(move):
            return True
    return False


def assess_eligibility(board: chess.Board, *, configured_piece_limit: int) -> Eligibility:
    """Eligibility is necessary but not sufficient — coverage depends on installed tables."""
    reasons: list[str] = []
    piece_count = len(board.piece_map())
    castling = bool(board.castling_rights)
    has_ep = board.ep_square is not None
    ep_legal = _ep_capture_legal(board) if has_ep else False

    within = piece_count <= configured_piece_limit
    if piece_count > configured_piece_limit:
        reasons.append(f"piece_count {piece_count} exceeds configured limit {configured_piece_limit}")
    if piece_count > MAX_SYZYGY_PIECES:
        reasons.append(f"piece_count {piece_count} exceeds Syzygy maximum {MAX_SYZYGY_PIECES}")

    syzygy_castle_block = castling
    if syzygy_castle_block:
        reasons.append("castling_rights present; Syzygy tables exclude castling positions")

    if has_ep and not ep_legal:
        reasons.append("en_passant square set but no legal EP capture (ignored for eligibility)")

    eligible = within and piece_count <= MAX_SYZYGY_PIECES and not syzygy_castle_block
    if eligible:
        reasons.append("geometrically eligible under configured limit; coverage still depends on installed/remote tables")

    return Eligibility(
        geometrically_valid=True,
        piece_count=piece_count,
        within_configured_limit=within,
        castling_rights=castling,
        has_en_passant=has_ep,
        ep_capture_legal=ep_legal,
        syzygy_castling_ineligible=syzygy_castle_block,
        eligible_for_probe=eligible,
        reasons=tuple(reasons),
    )


def material_key(board: chess.Board) -> str:
    """Syzygy-style material key (e.g. KQvK, KRPvKR) for diagnostics — not a file existence proof."""
    white: list[str] = []
    black: list[str] = []
    order = [chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN]
    letters = {
        chess.KING: "K",
        chess.QUEEN: "Q",
        chess.ROOK: "R",
        chess.BISHOP: "B",
        chess.KNIGHT: "N",
        chess.PAWN: "P",
    }
    for pt in order:
        white.extend(letters[pt] * len(board.pieces(pt, chess.WHITE)))
        black.extend(letters[pt] * len(board.pieces(pt, chess.BLACK)))
    return f"{''.join(white)}v{''.join(black)}"

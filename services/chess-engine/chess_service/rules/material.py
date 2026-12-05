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
_PIECE_WORD = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
}


def counts(board: chess.Board, color: chess.Color) -> dict[chess.PieceType, int]:
    return {piece_type: len(board.pieces(piece_type, color)) for piece_type in COUNTED_PIECES}


def balance(board: chess.Board) -> int:
    """White's nominal material minus Black's, in centipawns."""
    return sum(
        value * (len(board.pieces(piece_type, chess.WHITE)) - len(board.pieces(piece_type, chess.BLACK)))
        for piece_type, value in NOMINAL_VALUE.items()
    )


def count_deltas(board: chess.Board) -> dict[chess.PieceType, int]:
    """White-minus-Black piece counts by type (not nominal values)."""
    return {
        piece_type: len(board.pieces(piece_type, chess.WHITE)) - len(board.pieces(piece_type, chess.BLACK))
        for piece_type in COUNTED_PIECES
    }


def inventory_both(board: chess.Board) -> dict[str, dict[str, int]]:
    """Wire-friendly piece counts for both colours."""
    names = {chess.PAWN: "pawn", chess.KNIGHT: "knight", chess.BISHOP: "bishop", chess.ROOK: "rook", chess.QUEEN: "queen"}

    def side(color: chess.Color) -> dict[str, int]:
        return {names[pt]: n for pt, n in counts(board, color).items()}

    return {"white": side(chess.WHITE), "black": side(chess.BLACK), "balance_cp": balance(board)}


def pure_pawn_imbalance(board: chess.Board) -> bool:
    """True when the only non-zero piece-count delta is pawns (or everything is equal)."""
    deltas = count_deltas(board)
    non_pawn = [pt for pt in COUNTED_PIECES if pt != chess.PAWN and deltas[pt] != 0]
    return not non_pawn


def imbalance_summary(board: chess.Board) -> str:
    """Human-readable material imbalance using piece language, not raw pawn metaphors.

    Nominal centipawn balance remains available separately via `balance()`. Winning a rook
    is described as being up a rook (plus any residual pawns/minors), never as 'N pawns up'.
    """
    deltas = count_deltas(board)
    if all(v == 0 for v in deltas.values()):
        return "material is equal"

    bal = balance(board)
    if bal == 0:
        # Same nominal total (piece mixes may still differ, e.g. rook+pawn vs two minors).
        return "material is equal"

    # Prefer describing the side that is ahead in nominal value.
    # Include both positive and negative piece-count deltas from that side's view
    # (e.g. rook up / pawn down → "up a rook but a pawn down", not "up a rook and a pawn").
    ahead = chess.WHITE if bal > 0 else chess.BLACK
    sign = 1 if ahead == chess.WHITE else -1
    ups: list[str] = []
    downs: list[str] = []
    order = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)
    for pt in order:
        d = sign * deltas[pt]
        if d == 0:
            continue
        word = _PIECE_WORD[pt]
        phrase = f"a {word}" if abs(d) == 1 else f"{abs(d)} {word}s"
        if d > 0:
            ups.append(phrase)
        else:
            downs.append(phrase)
    if not ups and not downs:
        return "material is equal"
    side = "White" if ahead == chess.WHITE else "Black"
    if ups and not downs:
        return f"{side} is up {ups[0]}" if len(ups) == 1 else f"{side} is up {' and '.join(ups)}"
    if downs and not ups:
        return f"{side} is down {downs[0]}" if len(downs) == 1 else f"{side} is down {' and '.join(downs)}"
    up_part = ups[0] if len(ups) == 1 else " and ".join(ups)
    down_part = downs[0] if len(downs) == 1 else " and ".join(downs)
    return f"{side} is up {up_part} but {down_part} down"


def delta_between(before: chess.Board, after: chess.Board) -> dict[str, int]:
    """Change in White-minus-Black piece counts from `before` to `after`."""
    b, a = count_deltas(before), count_deltas(after)
    return {chess.piece_name(pt): a[pt] - b[pt] for pt in COUNTED_PIECES}

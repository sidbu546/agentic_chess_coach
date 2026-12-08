"""Role-relative endgame geometry primitives.

Recognition alone must not imply a theoretical outcome.
Pawn direction, STM, EP, and bishop colors are preserved — not assumed invariant
under naive color flips without adjusting those facts.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import chess


def king_distance(a: chess.Square, b: chess.Square) -> int:
    return chess.square_distance(a, b)


def pawn_promotion_square(pawn_sq: chess.Square, color: chess.Color) -> chess.Square:
    file = chess.square_file(pawn_sq)
    rank = 7 if color == chess.WHITE else 0
    return chess.square(file, rank)


def pawn_forward_rank_delta(color: chess.Color) -> int:
    return 1 if color == chess.WHITE else -1


@dataclass(frozen=True)
class OppositionGeometry:
    """Direct/distant opposition geometry. Does not prove a win or draw."""

    applicable: bool
    kings_on_same_file: bool
    kings_on_same_rank: bool
    file_distance: int
    rank_distance: int
    chebyshev: int
    direct_opposition: bool  # same file/rank, distance 2, odd intervening empty
    distant_opposition: bool  # same file/rank, even distance > 2
    side_to_move: str
    notes: str

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def opposition_geometry(board: chess.Board) -> OppositionGeometry:
    wk = board.king(chess.WHITE)
    bk = board.king(chess.BLACK)
    if wk is None or bk is None:
        return OppositionGeometry(
            False, False, False, 0, 0, 0, False, False,
            "white" if board.turn == chess.WHITE else "black",
            "missing king",
        )
    fd = abs(chess.square_file(wk) - chess.square_file(bk))
    rd = abs(chess.square_rank(wk) - chess.square_rank(bk))
    same_f = fd == 0
    same_r = rd == 0
    cheb = max(fd, rd)
    direct = (same_f or same_r) and cheb == 2 and (fd + rd == 2)
    distant = (same_f or same_r) and cheb > 2 and (cheb % 2 == 0) and (fd == 0 or rd == 0)
    return OppositionGeometry(
        applicable=True,
        kings_on_same_file=same_f,
        kings_on_same_rank=same_r,
        file_distance=fd,
        rank_distance=rd,
        chebyshev=cheb,
        direct_opposition=direct,
        distant_opposition=distant,
        side_to_move="white" if board.turn == chess.WHITE else "black",
        notes="Opposition geometry only; key-square access and tempi decide conversion.",
    )


@dataclass(frozen=True)
class SquareRuleResult:
    """Rule-of-square for a single passed pawn vs lone defending king (approx)."""

    applicable: bool
    pawn_square: str | None
    promotion_square: str | None
    defending_king: str | None
    pawn_side: str | None
    king_outside_square: bool | None
    notes: str

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def square_rule(board: chess.Board, pawn_sq: chess.Square, pawn_color: chess.Color) -> SquareRuleResult:
    """Geometric square rule. Ignores other pieces; not a proof of promotion."""
    defender = not pawn_color
    dk = board.king(defender)
    promo = pawn_promotion_square(pawn_sq, pawn_color)
    if dk is None:
        return SquareRuleResult(False, None, None, None, None, None, "no defending king")
    # Steps for pawn to promote (accounting for double-step only from start rank — conservative).
    pr = chess.square_rank(pawn_sq)
    if pawn_color == chess.WHITE:
        steps = 7 - pr
        if pr == 1:
            steps = max(steps - 1, 0)  # potential double push shortens geometric square
    else:
        steps = pr
        if pr == 6:
            steps = max(steps - 1, 0)
    # Classic square: king must reach promo in <= steps with pawn to move, or steps-1 if pawn just moved.
    # We use STM-aware bound: if pawn side to move, king needs distance <= steps; else <= steps.
    dist = king_distance(dk, promo)
    # Expand square along file of pawn — use chebyshev to promo as conservative proxy.
    outside = dist > steps if board.turn == pawn_color else dist > max(steps - 1, 0)
    return SquareRuleResult(
        applicable=True,
        pawn_square=chess.square_name(pawn_sq),
        promotion_square=chess.square_name(promo),
        defending_king=chess.square_name(dk),
        pawn_side="white" if pawn_color == chess.WHITE else "black",
        king_outside_square=outside,
        notes="Approximate geometric square; other pieces invalidate this alone.",
    )


def key_squares_kp(pawn_sq: chess.Square, color: chess.Color) -> set[chess.Square]:
    """Classical key squares for K+P vs K with pawn not on rook file and not yet on 6th/7th.

    White pawn on file f, rank r (0-7): key squares are on rank r+1 (if r<=4) the three
    squares f-1,f,f+1 when they exist; for advanced pawns the rule tightens.
    This is the textbook simplified set for teaching — not a complete corresponding-squares theory.
    """
    f = chess.square_file(pawn_sq)
    r = chess.square_rank(pawn_sq)
    keys: set[chess.Square] = set()
    if color == chess.WHITE:
        # Target ranks: for pawn on 2nd-4th, keys on 4th/5th/6th relative classic: rank pawn+2
        if r <= 3:
            target = r + 2
        else:
            target = min(r + 1, 7)
        for df in (-1, 0, 1):
            nf = f + df
            if 0 <= nf <= 7 and 0 <= target <= 7:
                keys.add(chess.square(nf, target))
        if r >= 4:
            for df in (-1, 0, 1):
                nf = f + df
                if 0 <= nf <= 7:
                    keys.add(chess.square(nf, min(r + 1, 7)))
    else:
        if r >= 4:
            target = r - 2
        else:
            target = max(r - 1, 0)
        for df in (-1, 0, 1):
            nf = f + df
            if 0 <= nf <= 7 and 0 <= target <= 7:
                keys.add(chess.square(nf, target))
        if r <= 3:
            for df in (-1, 0, 1):
                nf = f + df
                if 0 <= nf <= 7:
                    keys.add(chess.square(nf, max(r - 1, 0)))
    return keys


def square_is_light(sq: chess.Square) -> bool:
    """True for light squares (a1 is dark)."""
    return (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1


def bishop_controls_square(bishop_sq: chess.Square, target: chess.Square) -> bool:
    return square_is_light(bishop_sq) == square_is_light(target)


def passed_pawns(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    """Pawns with no opposing pawns on same/adjacent files ahead."""
    result: list[chess.Square] = []
    enemy = not color
    for sq in board.pieces(chess.PAWN, color):
        f = chess.square_file(sq)
        r = chess.square_rank(sq)
        blocked = False
        for ef in (f - 1, f, f + 1):
            if ef < 0 or ef > 7:
                continue
            for er in range(8):
                if color == chess.WHITE and er <= r:
                    continue
                if color == chess.BLACK and er >= r:
                    continue
                esq = chess.square(ef, er)
                p = board.piece_at(esq)
                if p is not None and p.piece_type == chess.PAWN and p.color == enemy:
                    blocked = True
                    break
            if blocked:
                break
        if not blocked:
            result.append(sq)
    return result


def connected_passed_pawns(board: chess.Board, color: chess.Color) -> list[tuple[chess.Square, chess.Square]]:
    pps = passed_pawns(board, color)
    pairs: list[tuple[chess.Square, chess.Square]] = []
    for i, a in enumerate(pps):
        for b in pps[i + 1 :]:
            if abs(chess.square_file(a) - chess.square_file(b)) == 1:
                pairs.append((a, b))
    return pairs


def rook_cuts_king(
    board: chess.Board,
    rook_sq: chess.Square,
    defending_king: chess.Square,
    *,
    cut_rank: bool = True,
) -> dict[str, Any]:
    """Whether a rook shares rank/file separating king from a side of the board (geometric)."""
    rf, rr = chess.square_file(rook_sq), chess.square_rank(rook_sq)
    kf, kr = chess.square_file(defending_king), chess.square_rank(defending_king)
    same_rank = rr == kr
    same_file = rf == kf
    # Cutoff: rook on a rank between king and opposite edge — simplified teaching signal
    return {
        "same_rank": same_rank,
        "same_file": same_file,
        "rank_cutoff_candidate": cut_rank and not same_rank,
        "file_distance": abs(rf - kf),
        "rank_distance": abs(rr - kr),
        "notes": "Geometric cutoff candidate only; checks and interpositions matter.",
    }


def defending_king_edge_metrics(king_sq: chess.Square) -> dict[str, Any]:
    f, r = chess.square_file(king_sq), chess.square_rank(king_sq)
    edge = f in (0, 7) or r in (0, 7)
    corner = f in (0, 7) and r in (0, 7)
    return {
        "square": chess.square_name(king_sq),
        "on_edge": edge,
        "on_corner": corner,
        "file": f,
        "rank": r,
    }


def checking_distance(checker_sq: chess.Square, king_sq: chess.Square) -> dict[str, Any]:
    """Chebyshev/file/rank distances for checking geometry — not proven perpetual."""
    return {
        "from": chess.square_name(checker_sq),
        "to_king": chess.square_name(king_sq),
        "chebyshev": king_distance(checker_sq, king_sq),
        "file_distance": abs(chess.square_file(checker_sq) - chess.square_file(king_sq)),
        "rank_distance": abs(chess.square_rank(checker_sq) - chess.square_rank(king_sq)),
        "notes": "Geometric checking distance only; effectiveness requires investigation.",
    }


def promotion_race_tempi(
    pawn_sq: chess.Square,
    pawn_color: chess.Color,
    defending_king: chess.Square,
    *,
    side_to_move: chess.Color,
) -> dict[str, Any]:
    """Rough tempi-to-promo vs king catch — geometric, not a race winner proof."""
    promo = pawn_promotion_square(pawn_sq, pawn_color)
    pr = chess.square_rank(pawn_sq)
    if pawn_color == chess.WHITE:
        pawn_steps = 7 - pr
        if pr == 1:
            pawn_steps = max(pawn_steps - 1, 0)
    else:
        pawn_steps = pr
        if pr == 6:
            pawn_steps = max(pawn_steps - 1, 0)
    king_steps = king_distance(defending_king, promo)
    stm_adjust = 0 if side_to_move == pawn_color else 1
    return {
        "pawn": chess.square_name(pawn_sq),
        "promotion": chess.square_name(promo),
        "pawn_tempi": pawn_steps,
        "king_tempi_to_promo": king_steps,
        "side_to_move": "white" if side_to_move == chess.WHITE else "black",
        "pawn_side_to_move": side_to_move == pawn_color,
        "geometric_margin": king_steps - pawn_steps - stm_adjust,
        "notes": "Static distances ignore interpositions, checks, and other pieces.",
    }


def rook_checking_lanes(
    board: chess.Board,
    rook_sq: chess.Square,
    king_sq: chess.Square,
) -> dict[str, Any]:
    """Whether rook shares file/rank with king (check lane candidate) and open path sample."""
    same_file = chess.square_file(rook_sq) == chess.square_file(king_sq)
    same_rank = chess.square_rank(rook_sq) == chess.square_rank(king_sq)
    aligned = same_file or same_rank
    blocked = False
    if aligned:
        for sq in chess.SquareSet(chess.between(rook_sq, king_sq)):
            if board.piece_at(sq) is not None:
                blocked = True
                break
    return {
        "rook": chess.square_name(rook_sq),
        "king": chess.square_name(king_sq),
        "same_file": same_file,
        "same_rank": same_rank,
        "aligned": aligned,
        "path_blocked": blocked,
        "direct_check_geometry": aligned and not blocked,
        "notes": "Lane geometry only; pins, interpositions, and discovered checks need investigation.",
    }


def wrong_bishop_rook_pawn_geometry(board: chess.Board) -> dict[str, Any] | None:
    """Detect K+B+RP vs K geometry: rook pawn + bishop that does not control promotion square color.

    Returns None if material does not match KBPvK with rook pawn.
    """
    # Count pieces
    if len(board.piece_map()) != 4:
        return None
    wb = list(board.pieces(chess.BISHOP, chess.WHITE))
    bb = list(board.pieces(chess.BISHOP, chess.BLACK))
    wp = list(board.pieces(chess.PAWN, chess.WHITE))
    bp = list(board.pieces(chess.PAWN, chess.BLACK))
    if len(wb) == 1 and len(wp) == 1 and not bb and not bp:
        color, bishop_sq, pawn_sq = chess.WHITE, wb[0], wp[0]
    elif len(bb) == 1 and len(bp) == 1 and not wb and not wp:
        color, bishop_sq, pawn_sq = chess.BLACK, bb[0], bp[0]
    else:
        return None
    pf = chess.square_file(pawn_sq)
    if pf not in (0, 7):
        return {
            "applicable": False,
            "reason": "pawn_not_rook_pawn",
            "pawn_file": pf,
        }
    promo = pawn_promotion_square(pawn_sq, color)
    controls = bishop_controls_square(bishop_sq, promo)
    defender = not color
    dk = board.king(defender)
    return {
        "applicable": True,
        "attacker": "white" if color == chess.WHITE else "black",
        "pawn_square": chess.square_name(pawn_sq),
        "bishop_square": chess.square_name(bishop_sq),
        "promotion_square": chess.square_name(promo),
        "bishop_controls_promotion_color": controls,
        "wrong_colored_bishop": not controls,
        "defending_king": chess.square_name(dk) if dk is not None else None,
        "defending_king_in_promo_corner": (
            dk is not None and king_distance(dk, promo) == 0
        ) or (dk is not None and dk == promo),
        "defending_king_near_promo_corner": dk is not None and king_distance(dk, promo) <= 1,
        "notes": (
            "Wrong-colored bishop + rook pawn is a drawing motif only when the defending "
            "king can reach/hold the promotion corner; geometry alone is not the outcome."
        ),
    }

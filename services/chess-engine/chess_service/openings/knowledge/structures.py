"""Feature-based opening structure recognition (deterministic).

Matches are exact or approximate; never numeric confidence. Multiple matches allowed.
A match does not license every associated plan — applicability gates decide that.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import chess

from ...rules.structure import file_pawns, isolated_pawns, pawn_islands

# python-chess has no D_FILE-style aliases; files are 0..7 (a..h).
FILE_A, FILE_B, FILE_C, FILE_D, FILE_E, FILE_F, FILE_G, FILE_H = range(8)


@dataclass
class StructureMatch:
    structure_id: str
    title: str
    match_kind: str  # exact | approximate | related
    facts: list[str] = field(default_factory=list)
    missing_for_exact: list[str] = field(default_factory=list)
    disconfirming: list[str] = field(default_factory=list)
    caution: str = (
        "Structure match describes pawn/feature configuration only; "
        "associated plans require separate applicability checks."
    )

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def _pawn_files(board: chess.Board, color: chess.Color) -> set[int]:
    return {chess.square_file(sq) for sq in board.pieces(chess.PAWN, color)}


def _has_pawn(board: chess.Board, color: chess.Color, square: int) -> bool:
    p = board.piece_at(square)
    return bool(p and p.piece_type == chess.PAWN and p.color == color)


def _count_pawns_on_file(board: chess.Board, color: chess.Color, file: int) -> int:
    return sum(
        1
        for sq in board.pieces(chess.PAWN, color)
        if chess.square_file(sq) == file
    )


def recognize_iqp(board: chess.Board) -> StructureMatch | None:
    """Isolated queen pawn on the d-file for either side."""
    matches = []
    for color, label in ((chess.WHITE, "white"), (chess.BLACK, "black")):
        d_pawns = [sq for sq in board.pieces(chess.PAWN, color) if chess.square_file(sq) == FILE_D]
        if len(d_pawns) != 1:
            continue
        sq = d_pawns[0]
        if sq in isolated_pawns(board, color):
            matches.append((label, sq))
    if not matches:
        return None
    facts = [f"{lab} isolated d-pawn on {chess.square_name(sq)}" for lab, sq in matches]
    return StructureMatch("struct_iqp", "Isolated queen's pawn", "exact", facts=facts)


def recognize_hanging_pawns(board: chess.Board) -> StructureMatch | None:
    """c+d hanging pair (no neighboring pawns on b/e) for a side."""
    for color, label in ((chess.WHITE, "white"), (chess.BLACK, "black")):
        files = _pawn_files(board, color)
        if FILE_C in files and FILE_D in files:
            if FILE_B not in files and FILE_E not in files:
                if _count_pawns_on_file(board, color, FILE_C) >= 1 and _count_pawns_on_file(
                    board, color, FILE_D
                ) >= 1:
                    return StructureMatch(
                        "struct_hanging_pawns",
                        "Hanging pawns (c+d)",
                        "exact",
                        facts=[f"{label} pawns on c and d without b/e neighbors"],
                    )
    return None


def recognize_carlsbad(board: chess.Board) -> StructureMatch | None:
    """Carlsbad-like: White pawns c3+d4, Black c6+d5 (or colors reversed), semi-open files typical."""
    # Classic Exchange QGD: White c3 d4, Black c6 d5, no e-pawns traded yet or e-file open-ish
    w_c3 = _has_pawn(board, chess.WHITE, chess.C3)
    w_d4 = _has_pawn(board, chess.WHITE, chess.D4)
    b_c6 = _has_pawn(board, chess.BLACK, chess.C6)
    b_d5 = _has_pawn(board, chess.BLACK, chess.D5)
    if w_c3 and w_d4 and b_c6 and b_d5:
        missing = []
        # Prefer no white c4 / black c5 for "classic" carlsbad
        if _has_pawn(board, chess.WHITE, chess.C4) or _has_pawn(board, chess.BLACK, chess.C5):
            return StructureMatch(
                "struct_carlsbad",
                "Carlsbad-type center",
                "approximate",
                facts=["c3/d4 vs c6/d5 present"],
                missing_for_exact=["c-file still contested by advanced c-pawns"],
            )
        return StructureMatch(
            "struct_carlsbad",
            "Carlsbad-type center",
            "exact",
            facts=["White c3+d4 vs Black c6+d5"],
        )
    # reversed
    if _has_pawn(board, chess.BLACK, chess.C6) and _has_pawn(board, chess.BLACK, chess.D5) is False:
        pass
    b_c3 = _has_pawn(board, chess.BLACK, chess.C6)  # noqa: mirror hard — skip complex reverse for v1
    return None


def recognize_maroczy(board: chess.Board) -> StructureMatch | None:
    """Maróczy: White pawns on c4 and e4, no d-pawn (or d-pawn traded), Black often d6/e6/c5 structures."""
    if not (_has_pawn(board, chess.WHITE, chess.C4) and _has_pawn(board, chess.WHITE, chess.E4)):
        return None
    facts = ["White pawns on c4 and e4"]
    missing = []
    if any(chess.square_file(sq) == FILE_D for sq in board.pieces(chess.PAWN, chess.WHITE)):
        return StructureMatch(
            "struct_maroczy",
            "Maróczy Bind",
            "approximate",
            facts=facts + ["White still has a d-pawn"],
            missing_for_exact=["White d-file pawnless for classic bind"],
        )
    if not (
        _has_pawn(board, chess.BLACK, chess.D6)
        or _has_pawn(board, chess.BLACK, chess.E6)
        or _has_pawn(board, chess.BLACK, chess.C5)
    ):
        missing.append("Black lacks typical d6/e6/c5 bind targets")
        return StructureMatch(
            "struct_maroczy",
            "Maróczy Bind",
            "approximate",
            facts=facts,
            missing_for_exact=missing,
        )
    return StructureMatch("struct_maroczy", "Maróczy Bind", "exact", facts=facts)


def recognize_hedgehog(board: chess.Board) -> StructureMatch | None:
    """Hedgehog-type: Black pawns on a6,b6,d6,e6 (often c-file semi-open for Black)."""
    need = [chess.A6, chess.B6, chess.D6, chess.E6]
    if all(_has_pawn(board, chess.BLACK, sq) for sq in need):
        kind = "exact"
        missing = []
        if _has_pawn(board, chess.BLACK, chess.C5) or _has_pawn(board, chess.BLACK, chess.C6):
            kind = "approximate"
            missing.append("c-pawn still present / advanced")
        return StructureMatch(
            "struct_hedgehog",
            "Hedgehog-type",
            kind,
            facts=["Black pawns a6/b6/d6/e6"],
            missing_for_exact=missing,
        )
    # near-miss
    present = sum(1 for sq in need if _has_pawn(board, chess.BLACK, sq))
    if present >= 3 and _has_pawn(board, chess.BLACK, chess.D6) and _has_pawn(board, chess.BLACK, chess.E6):
        return StructureMatch(
            "struct_hedgehog",
            "Hedgehog-type",
            "approximate",
            facts=[f"{present}/4 of a6/b6/d6/e6 present"],
            missing_for_exact=["full a6/b6/d6/e6 set"],
        )
    return None


def recognize_scheveningen(board: chess.Board) -> StructureMatch | None:
    """Scheveningen-type: Black d6+e6, Open Sicilian files (no black c-pawn)."""
    if not (_has_pawn(board, chess.BLACK, chess.D6) and _has_pawn(board, chess.BLACK, chess.E6)):
        return None
    if any(chess.square_file(sq) == FILE_C for sq in board.pieces(chess.PAWN, chess.BLACK)):
        return StructureMatch(
            "struct_scheveningen",
            "Scheveningen-type",
            "approximate",
            facts=["Black d6+e6"],
            missing_for_exact=["Black still has a c-pawn"],
        )
    # Prefer white pawn e4 present
    facts = ["Black d6+e6 without c-pawn"]
    if _has_pawn(board, chess.WHITE, chess.E4):
        facts.append("White e4 present")
    return StructureMatch("struct_scheveningen", "Scheveningen-type", "exact", facts=facts)


def recognize_open_sicilian(board: chess.Board) -> StructureMatch | None:
    """Open Sicilian skeleton: White e4, no black c-pawn, open/semi-open c/d."""
    if not _has_pawn(board, chess.WHITE, chess.E4):
        return None
    black_c = any(chess.square_file(sq) == FILE_C for sq in board.pieces(chess.PAWN, chess.BLACK))
    if black_c:
        return None
    fps = file_pawns(board)
    c_semi = any(fp.file == FILE_C and (fp.is_open or fp.semi_open_for is not None) for fp in fps)
    d_semi = any(fp.file == FILE_D and (fp.is_open or fp.semi_open_for is not None) for fp in fps)
    if not (c_semi and d_semi):
        if c_semi or d_semi:
            return StructureMatch(
                "struct_open_sicilian",
                "Open Sicilian structure",
                "approximate",
                facts=["White e4; Black without c-pawn; partial c/d openness"],
                missing_for_exact=["Both c and d files open or semi-open"],
            )
        return None
    return StructureMatch(
        "struct_open_sicilian",
        "Open Sicilian structure",
        "exact",
        facts=["White e4; Black without c-pawn; c/d files open or semi-open"],
    )


def recognize_french_chain(board: chess.Board) -> StructureMatch | None:
    """Closed French chain: White e5 + d4, Black e6 + d5 (Advance-type)."""
    if _has_pawn(board, chess.WHITE, chess.E5) and _has_pawn(board, chess.WHITE, chess.D4):
        if _has_pawn(board, chess.BLACK, chess.E6) and _has_pawn(board, chess.BLACK, chess.D5):
            return StructureMatch(
                "struct_french_chain",
                "Closed French pawn chain",
                "exact",
                facts=["White d4/e5 vs Black d5/e6"],
            )
    return None


def recognize_french_exchange(board: chess.Board) -> StructureMatch | None:
    if _has_pawn(board, chess.WHITE, chess.D4) and _has_pawn(board, chess.BLACK, chess.D5):
        # no e-pawns for either side on e-file often
        w_e = any(chess.square_file(sq) == FILE_E for sq in board.pieces(chess.PAWN, chess.WHITE))
        b_e = any(chess.square_file(sq) == FILE_E for sq in board.pieces(chess.PAWN, chess.BLACK))
        if not w_e and not b_e:
            return StructureMatch(
                "struct_french_exchange",
                "French Exchange center",
                "exact",
                facts=["Symmetrical d-pawns with e-pawns gone"],
            )
    return None


def recognize_kid_locked(board: chess.Board) -> StructureMatch | None:
    """KID locked: White d5/e4/c4-ish, Black d6/e5/g6."""
    if not (_has_pawn(board, chess.BLACK, chess.D6) and _has_pawn(board, chess.BLACK, chess.E5)):
        return None
    if not (_has_pawn(board, chess.WHITE, chess.D5) and _has_pawn(board, chess.WHITE, chess.E4)):
        return StructureMatch(
            "struct_kid_locked",
            "King's Indian locked center",
            "approximate",
            facts=["Black d6+e5"],
            missing_for_exact=["White d5+e4 clamp"],
        )
    facts = ["White d5/e4 vs Black d6/e5"]
    if _has_pawn(board, chess.BLACK, chess.G6):
        facts.append("Black g6 (fianchetto shell)")
    return StructureMatch("struct_kid_locked", "King's Indian locked center", "exact", facts=facts)


def recognize_benoni(board: chess.Board) -> StructureMatch | None:
    """Benoni: White d5, Black c5+d6 (often e-pawn traded or on e7)."""
    if _has_pawn(board, chess.WHITE, chess.D5) and _has_pawn(board, chess.BLACK, chess.C5) and _has_pawn(
        board, chess.BLACK, chess.D6
    ):
        return StructureMatch(
            "struct_benoni",
            "Benoni structure",
            "exact",
            facts=["White d5 vs Black c5+d6"],
        )
    return None


def recognize_stonewall(board: chess.Board) -> StructureMatch | None:
    """Stonewall: f4+e3+d4 (White) or f5+e6+d5 (Black)."""
    if _has_pawn(board, chess.WHITE, chess.F4) and _has_pawn(board, chess.WHITE, chess.E3) and _has_pawn(
        board, chess.WHITE, chess.D4
    ):
        return StructureMatch(
            "struct_stonewall",
            "Stonewall",
            "exact",
            facts=["White pawns f4/e3/d4"],
        )
    if _has_pawn(board, chess.BLACK, chess.F5) and _has_pawn(board, chess.BLACK, chess.E6) and _has_pawn(
        board, chess.BLACK, chess.D5
    ):
        return StructureMatch(
            "struct_stonewall",
            "Stonewall",
            "exact",
            facts=["Black pawns f5/e6/d5"],
        )
    return None


def recognize_open_center(board: chess.Board) -> StructureMatch | None:
    """Open center: neither side has d/e pawns on 4th/5th central squares."""
    central = []
    for color in (chess.WHITE, chess.BLACK):
        for sq in board.pieces(chess.PAWN, color):
            f, r = chess.square_file(sq), chess.square_rank(sq)
            if f in (FILE_D, FILE_E) and r in (3, 4):  # ranks 4-5
                central.append(sq)
    if central:
        return None
    # Need evidence pieces developed / files open
    fps = file_pawns(board)
    openish = [fp for fp in fps if fp.file in (FILE_D, FILE_E) and fp.is_open]
    if openish:
        return StructureMatch(
            "struct_open_center",
            "Open center",
            "approximate",
            facts=["No d/e pawns on ranks 4-5; d/e file(s) open"],
        )
    return None


def recognize_italian_center(board: chess.Board) -> StructureMatch | None:
    """Quiet Italian/Spanish-ish: e4/e5 present, often c3 or d3 for White.

    Excludes locked Indian centers (White d5 vs Black d6) and broad c4 clamps
    that are not open-game Italian/Spanish formations.
    """
    if not (_has_pawn(board, chess.WHITE, chess.E4) and _has_pawn(board, chess.BLACK, chess.E5)):
        return None
    if _has_pawn(board, chess.WHITE, chess.D5) and _has_pawn(board, chess.BLACK, chess.D6):
        return None
    if _has_pawn(board, chess.WHITE, chess.C4) and not (
        _has_pawn(board, chess.WHITE, chess.C3) or _has_pawn(board, chess.WHITE, chess.D3)
    ):
        # English/Maróczy-style c4 without Italian support pawns
        return None
    facts = ["e4 vs e5"]
    kind = "related"
    if _has_pawn(board, chess.WHITE, chess.D3) or _has_pawn(board, chess.WHITE, chess.C3):
        kind = "exact"
        facts.append("White supporting with d3/c3")
    return StructureMatch("struct_italian_center", "Open-game e4/e5 center", kind, facts=facts)


RECOGNIZERS: list[Callable[[chess.Board], StructureMatch | None]] = [
    recognize_iqp,
    recognize_hanging_pawns,
    recognize_carlsbad,
    recognize_maroczy,
    recognize_hedgehog,
    recognize_scheveningen,
    recognize_open_sicilian,
    recognize_french_chain,
    recognize_french_exchange,
    recognize_kid_locked,
    recognize_benoni,
    recognize_stonewall,
    recognize_open_center,
    recognize_italian_center,
]


def recognize_structures(board: chess.Board) -> list[StructureMatch]:
    out: list[StructureMatch] = []
    for fn in RECOGNIZERS:
        m = fn(board)
        if m:
            out.append(m)
    return out

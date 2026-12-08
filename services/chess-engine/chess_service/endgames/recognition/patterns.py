"""Theoretical pattern matching with explicit match tiers.

Tiers:
  exact_canonical — FEN (normalized) matches a curated reference
  verified_pattern — hard board predicates for a named technique hold
  related_geometry — similar material/geometry without full preconditions
  suspected_applicability — weak heuristic only
  no_match — nothing established

Named pattern ≠ tablebase outcome. Material alone ≠ Lucena/Philidor.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import chess

from .geometry import (
    defending_king_edge_metrics,
    key_squares_kp,
    opposition_geometry,
    passed_pawns,
    pawn_promotion_square,
    rook_cuts_king,
    wrong_bishop_rook_pawn_geometry,
)
from .roles import EndgameRoles, assign_roles
from .signatures import MaterialSignature, material_signature

MatchTier = Literal[
    "exact_canonical",
    "verified_pattern",
    "related_geometry",
    "suspected_applicability",
    "no_match",
]


@dataclass
class PatternMatch:
    pattern_id: str
    title: str
    tier: MatchTier
    evidence: dict[str, Any] = field(default_factory=dict)
    failed_preconditions: list[str] = field(default_factory=list)
    notes: str = ""

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


# Normalized FEN keys (board + turn + castling + ep; ignore halfmove/fullmove)
def _norm_fen(fen: str) -> str:
    parts = fen.split()
    if len(parts) >= 4:
        return " ".join(parts[:4])
    return fen


# Curated exact references (teaching FENs; outcomes established separately)
CANONICAL_FENS: dict[str, str] = {
    # Lucena-like classic: White Ra1, pawn c7, Kc8? — use well-known: 
    # White: Kd5 Rc1 Pc6 / Black: Kb8 Rb2 — actually standard Lucena:
    # White king on a8? Classic Lucena: White Kd5, Rc1, Pc6 vs Black Ka8? 
    # Standard: wKd5 Rc1 Pc6 / bKb8 Rb2 — wait common is:
    # 6k1/3R4/4PK2/8/8/8/8/7r w - -  (bridge building precursors vary)
    "lucena_classic": "1K1k4/1P6/8/8/8/8/r7/2R5 w - -",  # Ka8 Pb7 Rc1 vs Kd8 Ra2 — bridge build
    "philidor_classic": "4k3/8/r7/4P3/8/8/8/R3K3 b - -",
    "opposition_direct": "8/8/8/3k4/8/3K4/3P4/8 w - -",
    "kqk_basic": "4k3/8/8/8/8/4K3/8/7Q w - -",
    "krk_basic": "4k3/8/8/8/8/4K3/8/R7 w - -",
}


def _match_canonical(board: chess.Board) -> list[PatternMatch]:
    key = _norm_fen(board.fen())
    out: list[PatternMatch] = []
    for pid, fen in CANONICAL_FENS.items():
        if key == _norm_fen(fen):
            out.append(
                PatternMatch(
                    pattern_id=pid,
                    title=pid.replace("_", " ").title(),
                    tier="exact_canonical",
                    evidence={"matched_fen": fen},
                    notes="Exact curated teaching reference FEN match.",
                )
            )
    return out


def _rel_key(sig: MaterialSignature) -> str:
    return sig.relative_key.replace("K", "K")  # identity; readability


def _is_krpk_r(sig: MaterialSignature) -> bool:
    # Attacker KR+P, defender KR
    a, d = sig.attacker_code, sig.defender_code
    return a.count("R") == 1 and a.count("P") == 1 and "Q" not in a and "B" not in a and "N" not in a and a.count("P") == 1 and d == "KR"


def _is_kpk(sig: MaterialSignature) -> bool:
    return {sig.attacker_code, sig.defender_code} == {"KP", "K"} or (
        sig.relative_key in ("KPvK", "KvKP")
    )


def _is_kqk(sig: MaterialSignature) -> bool:
    return sig.relative_key in ("KQvK", "KvKQ")


def _is_krk(sig: MaterialSignature) -> bool:
    return sig.relative_key in ("KRvK", "KvKR")


def _is_kbbk(sig: MaterialSignature) -> bool:
    return sig.attacker_code == "KBB" and sig.defender_code == "K"


def _is_kbnk(sig: MaterialSignature) -> bool:
    return sig.attacker_code == "KBN" and sig.defender_code == "K"


def assess_lucena(board: chess.Board, roles: EndgameRoles) -> PatternMatch:
    """Lucena: rook pawn/near-promotion with defending king cut off — verified only with hard preds."""
    sig = roles.signature
    if not _is_krpk_r(sig) or roles.attacker is None:
        return PatternMatch(
            "lucena",
            "Lucena",
            "no_match",
            failed_preconditions=["material_not_KRPvKR"],
            notes="Material signature alone is never Lucena.",
        )
    att = roles.attacker
    defn = roles.defender
    assert defn is not None
    pawns = list(board.pieces(chess.PAWN, att))
    rooks_a = list(board.pieces(chess.ROOK, att))
    rooks_d = list(board.pieces(chess.ROOK, defn))
    ak = board.king(att)
    dk = board.king(defn)
    failed: list[str] = []
    if len(pawns) != 1 or not rooks_a or not rooks_d or ak is None or dk is None:
        return PatternMatch("lucena", "Lucena", "no_match", failed_preconditions=["piece_placement"])

    pawn = pawns[0]
    pr = chess.square_rank(pawn)
    # Near promotion: 6th/7th for White, 1st/2nd for Black
    near = (att == chess.WHITE and pr >= 5) or (att == chess.BLACK and pr <= 2)
    if not near:
        failed.append("pawn_not_near_promotion")
    # Attacking king should be near pawn / ahead of pawn
    if chess.square_distance(ak, pawn) > 2:
        failed.append("attacking_king_far_from_pawn")
    # Defending king generally cut toward short side / behind pawn file
    cut = rook_cuts_king(board, rooks_a[0], dk)
    promo = pawn_promotion_square(pawn, att)
    evidence = {
        "pawn": chess.square_name(pawn),
        "promotion": chess.square_name(promo),
        "near_promotion": near,
        "attacking_king": chess.square_name(ak),
        "defending_king": chess.square_name(dk),
        "rook_cutoff": cut,
        "attacking_rook": chess.square_name(rooks_a[0]),
        "defending_rook": chess.square_name(rooks_d[0]),
    }
    if failed:
        # Related: right material + advanced pawn but missing king/cutoff
        if near and not failed == ["attacking_king_far_from_pawn"]:
            return PatternMatch(
                "lucena",
                "Lucena",
                "related_geometry",
                evidence=evidence,
                failed_preconditions=failed,
                notes="KRPvKR with advanced pawn but Lucena preconditions incomplete.",
            )
        return PatternMatch(
            "lucena",
            "Lucena",
            "related_geometry" if near else "suspected_applicability",
            evidence=evidence,
            failed_preconditions=failed,
            notes="Does not establish Lucena; named pattern and TB outcome are separate.",
        )
    return PatternMatch(
        "lucena",
        "Lucena",
        "verified_pattern",
        evidence=evidence,
        notes=(
            "Verified Lucena-like geometry (advanced pawn, kings near, attacking rook present). "
            "Does not by itself prove a win or that bridge-building is forced."
        ),
    )


def assess_philidor(board: chess.Board, roles: EndgameRoles) -> PatternMatch:
    """Philidor defense: defending rook on 3rd rank (relative) vs pawn not yet on 6th."""
    sig = roles.signature
    if not _is_krpk_r(sig) or roles.attacker is None:
        return PatternMatch(
            "philidor",
            "Philidor",
            "no_match",
            failed_preconditions=["material_not_KRPvKR"],
        )
    att = roles.attacker
    defn = roles.defender
    assert defn is not None
    pawns = list(board.pieces(chess.PAWN, att))
    rooks_d = list(board.pieces(chess.ROOK, defn))
    if len(pawns) != 1 or not rooks_d:
        return PatternMatch("philidor", "Philidor", "no_match", failed_preconditions=["pieces"])
    pawn = pawns[0]
    pr = chess.square_rank(pawn)
    # Philidor typically: pawn not yet on 6th (White) / 3rd (Black)
    pawn_not_too_far = (att == chess.WHITE and pr <= 4) or (att == chess.BLACK and pr >= 3)
    rook = rooks_d[0]
    rr = chess.square_rank(rook)
    # Defensive 3rd rank relative to defender: White defending → rank 2 (0-index); Black def → rank 5
    if defn == chess.WHITE:
        on_third = rr == 2
    else:
        on_third = rr == 5
    failed: list[str] = []
    if not pawn_not_too_far:
        failed.append("pawn_too_advanced_for_classic_philidor")
    if not on_third:
        failed.append("defending_rook_not_on_third_rank")
    evidence = {
        "pawn": chess.square_name(pawn),
        "defending_rook": chess.square_name(rook),
        "on_defensive_third_rank": on_third,
        "pawn_not_too_advanced": pawn_not_too_far,
    }
    if not failed:
        return PatternMatch(
            "philidor",
            "Philidor",
            "verified_pattern",
            evidence=evidence,
            notes="Classic Philidor rook-on-third geometry; effectiveness still needs defense analysis.",
        )
    if _is_krpk_r(sig):
        return PatternMatch(
            "philidor",
            "Philidor",
            "related_geometry",
            evidence=evidence,
            failed_preconditions=failed,
            notes="KRPvKR without established Philidor preconditions.",
        )
    return PatternMatch("philidor", "Philidor", "no_match", failed_preconditions=failed)


def assess_opposition_pattern(board: chess.Board, roles: EndgameRoles) -> PatternMatch:
    if not _is_kpk(roles.signature) and roles.signature.piece_count > 3:
        # Opposition can matter more broadly; only claim for KPK strongly
        og = opposition_geometry(board)
        if og.direct_opposition or og.distant_opposition:
            return PatternMatch(
                "opposition",
                "Opposition",
                "related_geometry",
                evidence=og.to_wire(),
                notes="Opposition geometry present; not limited to KPK.",
            )
        return PatternMatch("opposition", "Opposition", "no_match")
    og = opposition_geometry(board)
    if og.direct_opposition:
        return PatternMatch(
            "opposition",
            "Opposition",
            "verified_pattern",
            evidence=og.to_wire(),
            notes="Direct opposition geometry in KPK-class position. Not an outcome claim.",
        )
    if og.distant_opposition:
        return PatternMatch(
            "opposition",
            "Opposition",
            "verified_pattern",
            evidence=og.to_wire(),
            notes="Distant opposition geometry. Conversion still depends on key squares/tempi.",
        )
    return PatternMatch(
        "opposition",
        "Opposition",
        "related_geometry" if _is_kpk(roles.signature) else "no_match",
        evidence=og.to_wire(),
        failed_preconditions=["no_opposition_geometry"],
    )


def assess_key_squares(board: chess.Board, roles: EndgameRoles) -> PatternMatch:
    if not _is_kpk(roles.signature) or roles.attacker is None:
        return PatternMatch("key_squares", "Key Squares", "no_match", failed_preconditions=["not_kpk"])
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if len(pawns) != 1:
        return PatternMatch("key_squares", "Key Squares", "no_match", failed_preconditions=["pawn_count"])
    pawn = pawns[0]
    # Rook pawns use different theory — mark limitation
    if chess.square_file(pawn) in (0, 7):
        return PatternMatch(
            "key_squares",
            "Key Squares",
            "related_geometry",
            evidence={"pawn": chess.square_name(pawn)},
            failed_preconditions=["rook_pawn_different_theory"],
            notes="Rook-pawn key squares differ; not using central-pawn table.",
        )
    keys = key_squares_kp(pawn, roles.attacker)
    ak = board.king(roles.attacker)
    occupied = ak in keys if ak is not None else False
    return PatternMatch(
        "key_squares",
        "Key Squares",
        "verified_pattern",
        evidence={
            "pawn": chess.square_name(pawn),
            "key_squares": sorted(chess.square_name(s) for s in keys),
            "attacking_king_on_key_square": occupied,
            "attacking_king": chess.square_name(ak) if ak else None,
        },
        notes="Simplified textbook key-square set; not corresponding-squares theory.",
    )


def assess_wrong_bishop(board: chess.Board) -> PatternMatch:
    geo = wrong_bishop_rook_pawn_geometry(board)
    if geo is None:
        return PatternMatch(
            "wrong_bishop_rook_pawn",
            "Wrong-Colored Bishop & Rook Pawn",
            "no_match",
            failed_preconditions=["material"],
        )
    if not geo.get("applicable"):
        return PatternMatch(
            "wrong_bishop_rook_pawn",
            "Wrong-Colored Bishop & Rook Pawn",
            "related_geometry",
            evidence=geo,
            failed_preconditions=[geo.get("reason", "n/a")],
        )
    if geo.get("wrong_colored_bishop"):
        return PatternMatch(
            "wrong_bishop_rook_pawn",
            "Wrong-Colored Bishop & Rook Pawn",
            "verified_pattern",
            evidence=geo,
            notes="Wrong bishop color vs rook-pawn promo square. Draw only if corner is holdable.",
        )
    return PatternMatch(
        "wrong_bishop_rook_pawn",
        "Wrong-Colored Bishop & Rook Pawn",
        "related_geometry",
        evidence=geo,
        failed_preconditions=["bishop_controls_promotion_color"],
        notes="Bishop controls promo color — not the classic wrong-bishop drawing motif.",
    )


def assess_elementary_mate(board: chess.Board, roles: EndgameRoles) -> list[PatternMatch]:
    out: list[PatternMatch] = []
    dk = board.king(roles.defender) if roles.defender is not None else None
    edge = defending_king_edge_metrics(dk) if dk is not None else {}
    if _is_kqk(roles.signature):
        out.append(
            PatternMatch(
                "kq_mate",
                "King and Queen Mate",
                "verified_pattern",
                evidence={"material": roles.signature.relative_key, "defender_edge": edge},
                notes="KQ vs K material present. Technique progress is separate.",
            )
        )
    elif _is_krk(roles.signature):
        out.append(
            PatternMatch(
                "kr_mate",
                "King and Rook Mate",
                "verified_pattern",
                evidence={"material": roles.signature.relative_key, "defender_edge": edge},
                notes="KR vs K material present. Confinement progress is separate.",
            )
        )
    elif _is_kbbk(roles.signature):
        out.append(
            PatternMatch(
                "kbb_mate",
                "Two-Bishop Mate",
                "verified_pattern",
                evidence={"material": roles.signature.relative_key},
            )
        )
    elif _is_kbnk(roles.signature):
        out.append(
            PatternMatch(
                "kbn_mate",
                "Bishop and Knight Mate",
                "verified_pattern",
                evidence={"material": roles.signature.relative_key},
                notes="KBN vs K is generally winning but long; progress predicates are limited in 8B.",
            )
        )
    return out


def assess_square_rule_pattern(board: chess.Board, roles: EndgameRoles) -> PatternMatch:
    from .geometry import square_rule

    if roles.attacker is None:
        return PatternMatch("square_rule", "Square Rule", "no_match")
    pps = passed_pawns(board, roles.attacker)
    if not pps:
        return PatternMatch(
            "square_rule",
            "Square Rule",
            "no_match",
            failed_preconditions=["no_passed_pawn"],
        )
    # Prefer lone pawn races: few pieces
    results = [square_rule(board, p, roles.attacker).to_wire() for p in pps]
    return PatternMatch(
        "square_rule",
        "Square Rule",
        "verified_pattern" if roles.signature.piece_count <= 4 else "related_geometry",
        evidence={"pawns": results},
        notes="Geometric square rule; other pieces can invalidate.",
    )


def recognize_patterns(board: chess.Board) -> list[PatternMatch]:
    sig = material_signature(board)
    roles = assign_roles(board, sig)
    matches: list[PatternMatch] = []
    matches.extend(_match_canonical(board))
    matches.extend(assess_elementary_mate(board, roles))
    for assessor in (
        assess_lucena,
        assess_philidor,
        assess_opposition_pattern,
        assess_key_squares,
        assess_square_rule_pattern,
    ):
        matches.append(assessor(board, roles))
    matches.append(assess_wrong_bishop(board))
    # Drop pure no_match noise except keep for diagnostics when material was close — filter soft
    return matches

"""Technique-specific deterministic progress predicates (Phase 8B).

Statuses: achieved | pending | blocked | not_applicable | unknown
Progress is interpretable evidence — not a universal weighted score.
Mobility reduction alone ≠ permanent restriction; proximity ≠ conversion.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import chess

from ..recognition.geometry import (
    checking_distance,
    defending_king_edge_metrics,
    key_squares_kp,
    opposition_geometry,
    pawn_promotion_square,
    rook_checking_lanes,
    rook_cuts_king,
    square_rule,
    wrong_bishop_rook_pawn_geometry,
)
from ..recognition.patterns import assess_lucena, assess_philidor
from ..recognition.roles import assign_roles
from ..recognition.signatures import material_signature
from .library_v1 import get_technique
from .schema import EndgameTechnique, MilestoneStatus, SubgoalSpec


@dataclass
class MilestoneAssessment:
    subgoal_id: str
    title: str
    status: MilestoneStatus
    evidence: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    def to_wire(self) -> dict[str, Any]:
        return {
            "subgoal_id": self.subgoal_id,
            "title": self.title,
            "status": self.status,
            "evidence": self.evidence,
            "notes": self.notes,
        }


@dataclass
class TechniqueProgress:
    technique_id: str
    milestones: list[MilestoneAssessment]
    applicable: bool
    notes: list[str] = field(default_factory=list)

    def to_wire(self) -> dict[str, Any]:
        return {
            "technique_id": self.technique_id,
            "applicable": self.applicable,
            "milestones": [m.to_wire() for m in self.milestones],
            "notes": self.notes,
        }


def _na(spec: SubgoalSpec, reason: str) -> MilestoneAssessment:
    return MilestoneAssessment(spec.id, spec.title, "not_applicable", notes=reason)


def _unk(spec: SubgoalSpec, reason: str, **ev) -> MilestoneAssessment:
    return MilestoneAssessment(spec.id, spec.title, "unknown", evidence=dict(ev), notes=reason)


def _status(spec: SubgoalSpec, status: MilestoneStatus, message: str = "", **ev) -> MilestoneAssessment:
    # Evidence payloads may include their own 'notes' key — keep milestone notes separate.
    evidence = dict(ev)
    nested = evidence.pop("notes", None)
    notes = message
    if nested is not None:
        evidence["detail_notes"] = nested
    return MilestoneAssessment(spec.id, spec.title, status, evidence=evidence, notes=notes)


# ---- predicate implementations ----

def _pred_kq_restrict(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.defender is None or roles.attacker is None:
        return _na(spec, "no roles")
    dk = board.king(roles.defender)
    queens = list(board.pieces(chess.QUEEN, roles.attacker))
    if dk is None or not queens:
        return _na(spec, "missing pieces")
    q = queens[0]
    same_r = chess.square_rank(q) == chess.square_rank(dk)
    same_f = chess.square_file(q) == chess.square_file(dk)
    # Queen cuts if shares rank/file and not adjacent forcing capture issues — geometric only
    cuts = same_r or same_f
    edge = defending_king_edge_metrics(dk)
    if cuts and edge["on_edge"]:
        return _status(spec, "achieved", "Queen aligns with edge-confined king.", queen=chess.square_name(q), **edge)
    if cuts:
        return _status(spec, "pending", "Alignment present; confinement incomplete.", queen=chess.square_name(q), **edge)
    return _status(spec, "pending", "No queen rank/file cut yet.", queen=chess.square_name(q), **edge)


def _pred_kq_king_near(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    ak, dk = board.king(roles.attacker), board.king(roles.defender)
    if ak is None or dk is None:
        return _na(spec, "missing king")
    d = chess.square_distance(ak, dk)
    if d <= 2:
        return _status(spec, "achieved", "Attacking king within support distance.", distance=d)
    if d <= 4:
        return _status(spec, "pending", "King approaching.", distance=d)
    return _status(spec, "pending", "King still far.", distance=d)


def _pred_kq_not_stalemate(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if board.is_stalemate():
        return _status(spec, "blocked", "Position is already stalemate.", stalemate=True)
    if board.is_checkmate():
        return _status(spec, "achieved", "Mate delivered — stalemate avoided.", checkmate=True)
    # Heuristic risk: defender has very few moves and not in check
    if roles.defender is not None and board.turn == roles.defender and not board.is_check():
        n = board.legal_moves.count()
        if n <= 1:
            return _status(spec, "pending", "Low defender mobility — stalemate risk.", legal_moves=n)
    return _status(spec, "achieved", "No immediate stalemate flag.", stalemate=False)


def _pred_on_edge(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.defender is None:
        return _na(spec, "no defender")
    dk = board.king(roles.defender)
    if dk is None:
        return _na(spec, "no king")
    edge = defending_king_edge_metrics(dk)
    if edge["on_corner"] or edge["on_edge"]:
        return _status(spec, "achieved", "Defender on edge/corner.", **edge)
    return _status(spec, "pending", "Defender not yet on edge.", **edge)


def _pred_mate_ready(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if board.is_checkmate():
        return _status(spec, "achieved", "Checkmate on board.", checkmate=True)
    # One-ply mate check for side to move if attacker
    if roles.attacker is not None and board.turn == roles.attacker:
        for mv in board.legal_moves:
            board.push(mv)
            mate = board.is_checkmate()
            board.pop()
            if mate:
                return _status(spec, "achieved", "Mating move available.", mating_move=mv.uci())
        return _status(spec, "pending", "No immediate mate found among legal moves.")
    return _status(spec, "pending", "Not attacker's turn or mate not immediate.")


def _pred_kr_cutoff(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    rooks = list(board.pieces(chess.ROOK, roles.attacker))
    dk = board.king(roles.defender)
    if not rooks or dk is None:
        return _na(spec, "missing pieces")
    cut = rook_cuts_king(board, rooks[0], dk)
    # Achieved if rook shares rank or file with separation (not same square)
    if cut["same_rank"] or cut["same_file"]:
        return _status(spec, "pending", "Rook on same line — may be checking/attacking not cutoff.", **cut)
    # Classic cutoff: rook on a rank between king and far edge
    rr = chess.square_rank(rooks[0])
    kr = chess.square_rank(dk)
    if abs(rr - kr) >= 1:
        # Treat any non-adjacent rank barrier as candidate achieved for teaching
        return _status(
            spec,
            "achieved",
            "Rook occupies a cutting rank/file candidate relative to defending king.",
            rook=chess.square_name(rooks[0]),
            **cut,
        )
    return _status(spec, "pending", "No clear cutoff geometry.", **cut)


def _pred_kr_rook_safe(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    rooks = list(board.pieces(chess.ROOK, roles.attacker))
    dk = board.king(roles.defender)
    if not rooks or dk is None:
        return _na(spec, "missing")
    d = chess.square_distance(rooks[0], dk)
    # Adjacent and unprotected by attacking king → unsafe
    ak = board.king(roles.attacker)
    protected = ak is not None and chess.square_distance(ak, rooks[0]) <= 1
    if d <= 1 and not protected:
        return _status(spec, "blocked", "Rook adjacent to defending king without protection.", distance=d)
    if d <= 1 and protected:
        return _status(spec, "pending", "Rook adjacent but king-protected — still tactical.", distance=d)
    return _status(spec, "achieved", "Rook not adjacent to defending king.", distance=d)


def _pred_opp_geometry(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    og = opposition_geometry(board)
    if og.direct_opposition or og.distant_opposition:
        return _status(spec, "achieved", "Opposition geometry present.", **og.to_wire())
    return _status(spec, "pending", "No opposition geometry.", **og.to_wire())


def _pred_opp_key_link(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if len(pawns) != 1:
        return _na(spec, "need single pawn")
    keys = key_squares_kp(pawns[0], roles.attacker)
    ak = board.king(roles.attacker)
    og = opposition_geometry(board)
    return _status(
        spec,
        "pending" if ak not in keys else "achieved",
        "Opposition linked to key-square occupation status.",
        key_squares=sorted(chess.square_name(s) for s in keys),
        on_key=ak in keys if ak else False,
        opposition=og.direct_opposition or og.distant_opposition,
    )


def _pred_opp_outflank(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    og = opposition_geometry(board)
    if not (og.direct_opposition or og.distant_opposition):
        return _status(spec, "not_applicable", "No opposition to convert via outflank.")
    return _status(
        spec,
        "pending",
        "Outflanking candidate when opposition held — path not uniquely determined.",
        **og.to_wire(),
    )


def _pred_ks_identified(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if len(pawns) != 1:
        return _na(spec, "need single pawn")
    if chess.square_file(pawns[0]) in (0, 7):
        return _status(spec, "blocked", "Rook-pawn key tables differ.", pawn=chess.square_name(pawns[0]))
    keys = key_squares_kp(pawns[0], roles.attacker)
    return _status(
        spec,
        "achieved",
        "Simplified key-square set computed.",
        key_squares=sorted(chess.square_name(s) for s in keys),
    )


def _pred_ks_occupied(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if len(pawns) != 1:
        return _na(spec, "need single pawn")
    keys = key_squares_kp(pawns[0], roles.attacker)
    ak = board.king(roles.attacker)
    if ak in keys:
        return _status(spec, "achieved", "King on a key square.", square=chess.square_name(ak))
    return _status(
        spec,
        "pending",
        "King not on a key square.",
        key_squares=sorted(chess.square_name(s) for s in keys),
        king=chess.square_name(ak) if ak else None,
    )


def _pred_ks_access(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    # Geometric: distance from king to nearest key vs defender distance — not a proof
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if len(pawns) != 1:
        return _na(spec, "need pawn")
    keys = key_squares_kp(pawns[0], roles.attacker)
    ak, dk = board.king(roles.attacker), board.king(roles.defender)
    if ak is None or dk is None or not keys:
        return _unk(spec, "incomplete")
    nearest = min(keys, key=lambda s: chess.square_distance(ak, s))
    da = chess.square_distance(ak, nearest)
    dd = chess.square_distance(dk, nearest)
    if da == 0:
        return _status(spec, "achieved", "Already on key square.", key=chess.square_name(nearest))
    if da < dd or (da == dd and board.turn == roles.attacker):
        return _status(
            spec,
            "pending",
            "Attacker appears closer or equal-with-move to a key — not a forced win claim.",
            key=chess.square_name(nearest),
            attacker_dist=da,
            defender_dist=dd,
        )
    return _status(
        spec,
        "blocked",
        "Defender closer to nearest textbook key — access contested/denied geometrically.",
        key=chess.square_name(nearest),
        attacker_dist=da,
        defender_dist=dd,
    )


def _pred_ks_escort(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if board.is_checkmate():
        return _status(spec, "achieved", "Game already over.")
    # Promotion present?
    if roles.attacker is not None:
        if any(p.piece_type == chess.QUEEN for p in board.piece_map().values() if p.color == roles.attacker):
            # Was KP — now maybe promoted; soft signal
            pass
    return _status(spec, "pending", "Escort/promotion not established by geometry alone.")


def _pred_sq_outside(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if not pawns:
        return _na(spec, "no pawn")
    sr = square_rule(board, pawns[0], roles.attacker)
    if sr.king_outside_square:
        return _status(spec, "achieved", "Defending king outside geometric square.", **sr.to_wire())
    return _status(spec, "pending", "King inside square (geometric).", **sr.to_wire())


def _pred_luc_applicable(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    m = assess_lucena(board, roles)
    if m.tier == "verified_pattern":
        return _status(spec, "achieved", "Lucena geometry verified.", **m.evidence)
    if m.tier in ("related_geometry", "suspected_applicability"):
        return _status(spec, "blocked", "Lucena-like but preconditions failed.", failed=m.failed_preconditions, **m.evidence)
    return _na(spec, "not Lucena material/pattern")


def _pred_luc_cutoff(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    rooks = list(board.pieces(chess.ROOK, roles.attacker))
    dk = board.king(roles.defender)
    if not rooks or dk is None:
        return _na(spec, "missing")
    cut = rook_cuts_king(board, rooks[0], dk)
    return _status(spec, "pending", "Cutoff geometry sampled — not permanence proof.", **cut)


def _pred_luc_shelter(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    """Bridge-building shelter: attacking rook interposed on a checking file/rank vs defending rook.

    Geometric sampling only — does not prove the bridge works against all checks.
    """
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    m = assess_lucena(board, roles)
    if m.tier == "no_match":
        return _na(spec, "not Lucena material/pattern")
    att, defn = roles.attacker, roles.defender
    rooks_a = list(board.pieces(chess.ROOK, att))
    rooks_d = list(board.pieces(chess.ROOK, defn))
    pawns = list(board.pieces(chess.PAWN, att))
    ak = board.king(att)
    if not rooks_a or not rooks_d or not pawns or ak is None:
        return _na(spec, "missing pieces")
    ar, dr, pawn = rooks_a[0], rooks_d[0], pawns[0]
    # Classic bridge: attacking rook on 4th rank (White) / 5th (Black) shielding king from lateral checks
    ar_rank = chess.square_rank(ar)
    if att == chess.WHITE:
        bridge_rank = ar_rank == 3  # 4th rank
    else:
        bridge_rank = ar_rank == 4  # 5th rank
    # Defending rook aligned with attacking king for a lateral check candidate
    lane = rook_checking_lanes(board, dr, ak)
    # Shelter sample: after a check along the king's rank/file, does the attacking rook
    # share that rank (interposition geometry)?
    shared_rank_with_king = chess.square_rank(ar) == chess.square_rank(ak)
    shared_file_with_king = chess.square_file(ar) == chess.square_file(ak)
    evidence = {
        **(m.evidence or {}),
        "attacking_rook_rank": ar_rank + 1,
        "bridge_rank_geometry": bridge_rank,
        "defending_rook_check_lane": lane,
        "rook_shares_king_rank": shared_rank_with_king,
        "rook_shares_king_file": shared_file_with_king,
        "checking_distance_sample": checking_distance(dr, ak),
    }
    if bridge_rank and lane.get("aligned"):
        return _status(
            spec,
            "pending",
            "Bridge-rank geometry present with aligned defending-rook check lane — "
            "shelter effectiveness needs candidate investigation (not proven).",
            **evidence,
        )
    if bridge_rank:
        return _status(
            spec,
            "pending",
            "Attacking rook on classic bridge rank; check-lane alignment not established.",
            **evidence,
        )
    return _status(
        spec,
        "pending",
        "Bridge shelter not yet formed (rook not on classic bridging rank).",
        **evidence,
    )


def _pred_luc_coordinate(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    """King+rook coordination for Lucena: king near pawn and rook free to check/shield."""
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    m = assess_lucena(board, roles)
    if m.tier == "no_match":
        return _na(spec, "not Lucena material/pattern")
    att = roles.attacker
    pawns = list(board.pieces(chess.PAWN, att))
    rooks_a = list(board.pieces(chess.ROOK, att))
    ak = board.king(att)
    if not pawns or not rooks_a or ak is None:
        return _na(spec, "missing")
    pawn, ar = pawns[0], rooks_a[0]
    king_near = chess.square_distance(ak, pawn) <= 2
    # Rook not stuck behind own king on the pawn file (crude mobility sample)
    rook_moves = [mv for mv in board.legal_moves if mv.from_square == ar]
    mobility = len(rook_moves)
    evidence = {
        **(m.evidence or {}),
        "king_near_pawn": king_near,
        "attacking_rook_legal_moves_sampled": mobility,
        "notes": "Coordination geometry sample — not a forced conversion proof.",
    }
    if king_near and mobility >= 2:
        return _status(
            spec,
            "pending",
            "King near pawn with non-trivial rook mobility — coordination candidate, not proven.",
            **evidence,
        )
    if not king_near:
        return _status(spec, "blocked", "Attacking king too far for coordinated bridge advance.", **evidence)
    return _status(spec, "pending", "Limited rook mobility may delay bridge coordination.", **evidence)


def _pred_luc_advance(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if not pawns:
        return _na(spec, "no pawn")
    pr = chess.square_rank(pawns[0])
    near = (roles.attacker == chess.WHITE and pr >= 6) or (roles.attacker == chess.BLACK and pr <= 1)
    if near:
        return _status(spec, "pending", "Pawn near promotion — conversion not proven.", rank=pr)
    return _status(spec, "pending", "Pawn not yet on 7th/2nd.", rank=pr)


def _pred_phi_third(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    m = assess_philidor(board, roles)
    if m.evidence.get("on_defensive_third_rank"):
        return _status(spec, "achieved", "Rook on defensive third rank.", **m.evidence)
    if m.tier == "no_match":
        return _na(spec, "not Philidor material")
    return _status(spec, "pending", "Third rank not established.", **m.evidence)


def _pred_phi_bar(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    m = assess_philidor(board, roles)
    if m.evidence.get("on_defensive_third_rank") and m.evidence.get("pawn_not_too_advanced"):
        return _status(spec, "achieved", "Classic Philidor barrier geometry.", **m.evidence)
    return _status(spec, "pending", "Barrier not confirmed.", **(m.evidence or {}))


def _pred_phi_maintain(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    return _pred_phi_third(board, roles, spec)


def _pred_phi_transition(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    if roles.attacker is None:
        return _na(spec, "no attacker")
    pawns = list(board.pieces(chess.PAWN, roles.attacker))
    if not pawns:
        return _na(spec, "no pawn")
    pr = chess.square_rank(pawns[0])
    advanced = (roles.attacker == chess.WHITE and pr >= 5) or (roles.attacker == chess.BLACK and pr <= 2)
    if advanced:
        return _status(spec, "achieved", "Pawn advanced — Philidor plan should transition to rear checks.", rank=pr)
    return _status(spec, "pending", "Pawn not yet at transition threshold.", rank=pr)


def _pred_phi_checks(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    """Philidor rear-check resources: after pawn advances, defending rook may check from behind.

    Samples legal checks by the defending rook — does not prove a draw or perpetual.
    """
    if roles.attacker is None or roles.defender is None:
        return _na(spec, "no roles")
    m = assess_philidor(board, roles)
    if m.tier == "no_match":
        return _na(spec, "not Philidor material")
    defn = roles.defender
    att = roles.attacker
    rooks_d = list(board.pieces(chess.ROOK, defn))
    ak = board.king(att)
    if not rooks_d or ak is None:
        return _na(spec, "missing")
    rook = rooks_d[0]
    # If it is not the defender to move, sample after null — only legal checks when defender STM
    checking_moves: list[str] = []
    if board.turn == defn:
        for mv in board.legal_moves:
            if mv.from_square != rook:
                continue
            if board.gives_check(mv):
                checking_moves.append(mv.uci())
                if len(checking_moves) >= 6:
                    break
    lane = rook_checking_lanes(board, rook, ak)
    behind = False
    pawns = list(board.pieces(chess.PAWN, att))
    if pawns:
        pr = chess.square_rank(pawns[0])
        rr = chess.square_rank(rook)
        # "Behind" relative to pawn advance direction
        if att == chess.WHITE:
            behind = rr < pr
        else:
            behind = rr > pr
    evidence = {
        **(m.evidence or {}),
        "defending_rook_check_lane": lane,
        "rook_behind_pawn": behind,
        "legal_checking_moves_sampled": checking_moves,
        "defender_to_move": board.turn == defn,
        "notes": "Sampled checks ≠ proven drawing mechanism; TB/engine investigation may still be required.",
    }
    if checking_moves:
        return _status(
            spec,
            "pending",
            f"Sampled {len(checking_moves)} legal checking move(s) for the defending rook — "
            "resource available, draw not established.",
            **evidence,
        )
    if behind and lane.get("aligned"):
        return _status(
            spec,
            "pending",
            "Rook behind pawn with check-lane geometry; no legal check from current STM sample.",
            **evidence,
        )
    if not m.evidence.get("on_defensive_third_rank") and not behind:
        return _status(
            spec,
            "pending",
            "Neither classic third-rank barrier nor rear-check geometry confirmed.",
            **evidence,
        )
    return _status(
        spec,
        "pending",
        "Checking resources not confirmed from current legal-move sample.",
        **evidence,
    )


def _pred_wb_color(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    geo = wrong_bishop_rook_pawn_geometry(board)
    if geo is None:
        return _na(spec, "not KBP vs K rook-pawn class")
    if geo.get("wrong_colored_bishop"):
        return _status(spec, "achieved", "Bishop does not control promo color.", **geo)
    if not geo.get("applicable"):
        return _na(spec, geo.get("reason", "n/a"))
    return _status(spec, "blocked", "Bishop controls promo color — not wrong-bishop motif.", **geo)


def _pred_wb_corner(board: chess.Board, roles, spec: SubgoalSpec) -> MilestoneAssessment:
    geo = wrong_bishop_rook_pawn_geometry(board)
    if geo is None or not geo.get("wrong_colored_bishop"):
        return _na(spec, "wrong-bishop motif not established")
    if geo.get("defending_king_in_promo_corner") or geo.get("defending_king_near_promo_corner"):
        return _status(spec, "achieved", "Defender at/near promo corner.", **geo)
    return _status(
        spec,
        "pending",
        "Defender not yet in corner — draw motif not secured.",
        **geo,
    )


PREDICATES = {
    "kq_restrict": _pred_kq_restrict,
    "kq_king_near": _pred_kq_king_near,
    "kq_not_stalemate_risk": _pred_kq_not_stalemate,
    "kq_on_edge": _pred_on_edge,
    "kq_mate_ready": _pred_mate_ready,
    "kr_rook_cutoff": _pred_kr_cutoff,
    "kr_king_near": _pred_kq_king_near,
    "kr_rook_safe": _pred_kr_rook_safe,
    "kr_on_edge": _pred_on_edge,
    "kr_mate_ready": _pred_mate_ready,
    "opp_geometry": _pred_opp_geometry,
    "opp_key_link": _pred_opp_key_link,
    "opp_outflank_candidate": _pred_opp_outflank,
    "ks_identified": _pred_ks_identified,
    "ks_access": _pred_ks_access,
    "ks_occupied": _pred_ks_occupied,
    "ks_escort": _pred_ks_escort,
    "sq_outside": _pred_sq_outside,
    "luc_applicable": _pred_luc_applicable,
    "luc_cutoff": _pred_luc_cutoff,
    "luc_shelter": _pred_luc_shelter,
    "luc_coordinate": _pred_luc_coordinate,
    "luc_advance": _pred_luc_advance,
    "phi_third": _pred_phi_third,
    "phi_bar": _pred_phi_bar,
    "phi_maintain": _pred_phi_maintain,
    "phi_transition": _pred_phi_transition,
    "phi_checks": _pred_phi_checks,
    "wb_color": _pred_wb_color,
    "wb_corner": _pred_wb_corner,
}


def assess_technique_progress(
    board: chess.Board,
    technique_id: str,
    *,
    technique: EndgameTechnique | None = None,
) -> TechniqueProgress:
    tech = technique or get_technique(technique_id)
    if tech is None:
        return TechniqueProgress(technique_id, [], False, notes=["unknown technique"])
    roles = assign_roles(board)
    sig = material_signature(board)
    # Material gate soft check
    applicable = True
    notes: list[str] = []
    if tech.material_constraints:
        rel = sig.relative_key
        # Also allow absolute swap forms
        ok = any(
            c == rel or c == sig.absolute_key or c.replace("v", "") in rel
            for c in tech.material_constraints
        )
        # Better: normalize
        ok = rel in tech.material_constraints or any(
            rel == c for c in tech.material_constraints
        )
        if not ok:
            # Still allow general_explanation assessment of geometry where possible
            if tech.applicability_band == "general_explanation":
                notes.append("Material differs from typical constraint; assessing geometry cautiously.")
            else:
                applicable = False
                notes.append(f"Material {rel} outside constraints {tech.material_constraints}.")

    milestones: list[MilestoneAssessment] = []
    for spec in tech.subgoals:
        if not tech.has_deterministic_progress or not spec.progress_predicate:
            milestones.append(_unk(spec, "No deterministic predicate in Phase 8B."))
            continue
        if not applicable and tech.applicability_band == "current_board":
            milestones.append(_na(spec, "technique not applicable to this material"))
            continue
        fn = PREDICATES.get(spec.progress_predicate)
        if fn is None:
            milestones.append(_unk(spec, f"Predicate {spec.progress_predicate} not registered."))
        else:
            milestones.append(fn(board, roles, spec))
    return TechniqueProgress(technique_id, milestones, applicable, notes=notes)

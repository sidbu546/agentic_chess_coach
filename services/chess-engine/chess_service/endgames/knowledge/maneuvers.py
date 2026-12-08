"""Bounded candidate maneuver generation and assessment (Phase 8B).

Not a general move-search engine. Generates small legal candidate sets for
selected techniques, optionally compared against shared tablebase probe budgets.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import chess

from ..budget import ProbeBudget
from ..recognition.roles import assign_roles
from .progress import assess_technique_progress

AssessmentKind = Literal[
    "win_preserved_milestone",
    "win_preserved_other_path",
    "win_preserved_no_milestone",
    "outcome_worsened_despite_geometry",
    "outcome_unavailable_geometry_only",
    "draw_preserved",
    "not_applicable",
]


@dataclass
class CandidateMove:
    uci: str
    san: str
    maneuver_class: str
    legal: bool = True
    notes: str = ""

    def to_wire(self) -> dict[str, Any]:
        return {
            "uci": self.uci,
            "san": self.san,
            "maneuver_class": self.maneuver_class,
            "legal": self.legal,
            "notes": self.notes,
        }


@dataclass
class CandidateAssessment:
    move: CandidateMove
    mechanical_progress: dict[str, Any]
    outcome: dict[str, Any] | None
    unresolved: list[str]
    assessment_kind: AssessmentKind
    notes: list[str] = field(default_factory=list)

    def to_wire(self) -> dict[str, Any]:
        return {
            "move": self.move.to_wire(),
            "mechanical_progress": self.mechanical_progress,
            "outcome": self.outcome,
            "unresolved": self.unresolved,
            "assessment_kind": self.assessment_kind,
            "notes": self.notes,
        }


def _legal_sans(board: chess.Board, move: chess.Move) -> str:
    try:
        return board.san(move)
    except Exception:
        return move.uci()


def generate_candidates(board: chess.Board, technique_id: str, *, limit: int = 12) -> list[CandidateMove]:
    """Small deterministic generators — scope disclosed; not exhaustive."""
    roles = assign_roles(board)
    out: list[CandidateMove] = []
    seen: set[str] = set()

    def add(move: chess.Move, cls: str, note: str = "") -> None:
        if len(out) >= limit:
            return
        if move not in board.legal_moves:
            return
        u = move.uci()
        if u in seen:
            return
        seen.add(u)
        out.append(CandidateMove(u, _legal_sans(board, move), cls, notes=note))

    if technique_id in ("kr_mate", "rook_cutoff", "lucena", "philidor"):
        if roles.attacker is not None:
            for sq in board.pieces(chess.ROOK, board.turn):
                for dest in chess.SQUARES:
                    mv = chess.Move(sq, dest)
                    if mv in board.legal_moves:
                        # Prefer moves that change rank (cutoff-ish)
                        if chess.square_rank(sq) != chess.square_rank(dest):
                            add(mv, "rook_cutoff_moves", "Rank-changing rook move candidate")
                        elif chess.square_file(sq) != chess.square_file(dest):
                            add(mv, "rook_cutoff_moves", "File-changing rook move candidate")
        if technique_id == "philidor" and roles.defender is not None and board.turn == roles.defender:
            for sq in board.pieces(chess.ROOK, board.turn):
                target_rank = 2 if board.turn == chess.WHITE else 5
                for f in range(8):
                    dest = chess.square(f, target_rank)
                    add(chess.Move(sq, dest), "maintain_third_rank", "Toward defensive third rank")

    if technique_id in ("kq_mate",):
        for sq in board.pieces(chess.QUEEN, board.turn):
            for dest in chess.SQUARES:
                mv = chess.Move(sq, dest)
                if mv in board.legal_moves:
                    add(mv, "queen_cutoff_moves", "Queen relocation candidate")
                    if len(out) >= limit:
                        break

    if technique_id in ("kq_mate", "kr_mate", "key_squares", "opposition", "lucena"):
        ak = board.king(board.turn)
        if ak is not None:
            for dest in chess.SQUARES:
                if chess.square_distance(ak, dest) == 1:
                    add(chess.Move(ak, dest), "king_approach", "King step")

    if technique_id in ("key_squares", "opposition", "pawn_races", "square_rule"):
        for sq in board.pieces(chess.PAWN, board.turn):
            for dest in chess.SQUARES:
                mv = chess.Move(sq, dest)
                if mv in board.legal_moves:
                    add(mv, "pawn_advance", "Pawn advance / capture candidate")
                # Promotions
                for promo in (chess.QUEEN, chess.ROOK):
                    mv2 = chess.Move(sq, dest, promotion=promo)
                    if mv2 in board.legal_moves:
                        add(mv2, "pawn_advance", "Promotion candidate")

    if technique_id in ("philidor", "active_defense", "queen_perpetual"):
        # Checking moves as defensive/attacking resource samples
        for mv in board.legal_moves:
            board.push(mv)
            chk = board.is_check()
            board.pop()
            if chk:
                add(mv, "candidate_checks", "Checking move sample")
                if len([c for c in out if c.maneuver_class == "candidate_checks"]) >= 4:
                    break

    return out[:limit]


def _milestone_delta(before: dict[str, str], after: dict[str, str]) -> dict[str, Any]:
    improved = []
    worsened = []
    for k, v in after.items():
        b = before.get(k)
        if b != v:
            if v == "achieved" and b != "achieved":
                improved.append(k)
            elif b == "achieved" and v != "achieved":
                worsened.append(k)
    return {"improved": improved, "worsened": worsened, "before": before, "after": after}


def assess_candidates(
    board: chess.Board,
    technique_id: str,
    *,
    budget: ProbeBudget | None = None,
    include_tablebase: bool = False,
    probe_fn=None,
    limit: int = 8,
) -> dict[str, Any]:
    """Compare mechanical progress vs optional TB outcome preservation.

    Nested technique comparisons must reuse the shared ProbeBudget (no silent reset).
    """
    candidates = generate_candidates(board, technique_id, limit=limit)
    before_prog = assess_technique_progress(board, technique_id)
    before_map = {m.subgoal_id: m.status for m in before_prog.milestones}

    parent_outcome = None
    if include_tablebase and probe_fn is not None:
        if budget is None:
            budget = ProbeBudget(max_probes=8)
        parent_outcome = probe_fn(board, budget)

    assessments: list[CandidateAssessment] = []
    for cand in candidates:
        move = chess.Move.from_uci(cand.uci)
        board.push(move)
        after_prog = assess_technique_progress(board, technique_id)
        after_map = {m.subgoal_id: m.status for m in after_prog.milestones}
        delta = _milestone_delta(before_map, after_map)
        unresolved = [
            "One-ply geometric improvement is not proof the technique succeeds against best defense.",
            "Outcome-preserving moves are not ranked by pedagogical value via DTZ/DTM.",
        ]
        outcome_wire = None
        kind: AssessmentKind = "outcome_unavailable_geometry_only"
        notes: list[str] = []

        if include_tablebase and probe_fn is not None and budget is not None:
            # Child position from opponent STM — provider WDL is from STM; convert for comparison
            child_raw = probe_fn(board, budget)
            outcome_wire = {
                "parent": parent_outcome,
                "child_stm": child_raw,
                "clock_interpretation": "unresolved_actual_clock",
                "notes": [
                    "WDL preservation is not an unconditional actual-game win (50-move / cursed / blessed).",
                    "Fresh-counter vs actual-clock interpretation left explicit.",
                ],
            }
            pw = (parent_outcome or {}).get("wdl")
            # Child WDL is from child's STM; parent WDL from parent STM.
            # Outcome for the player who moved: negate child WDL for comparison to parent.
            cw = (child_raw or {}).get("wdl")
            if pw is None or cw is None:
                kind = "outcome_unavailable_geometry_only"
                unresolved.append("Tablebase WDL unavailable for parent or child.")
            else:
                # After White moves, Black to move: child wdl>0 means Black wins.
                # For the mover, success means child_wdl <= 0 if parent was win (wdl>0), etc.
                mover_child = -int(cw) if cw is not None else None
                if pw > 0:
                    if mover_child is not None and mover_child > 0:
                        if delta["improved"]:
                            kind = "win_preserved_milestone"
                        elif delta["worsened"]:
                            kind = "win_preserved_other_path"
                            notes.append("Win preserved but some milestone markers worsened geometrically.")
                        else:
                            kind = "win_preserved_no_milestone"
                    elif mover_child == 0:
                        kind = "outcome_worsened_despite_geometry"
                        notes.append("Theoretical win became draw from mover's perspective.")
                    else:
                        kind = "outcome_worsened_despite_geometry"
                elif pw == 0:
                    if mover_child == 0:
                        kind = "draw_preserved"
                    elif mover_child is not None and mover_child < 0:
                        kind = "outcome_worsened_despite_geometry"
                    else:
                        kind = "win_preserved_other_path"  # improved to win
                else:
                    # Parent losing — defensive resource sampling
                    if mover_child is not None and mover_child >= pw:
                        kind = "draw_preserved" if mover_child == 0 else "win_preserved_other_path"
                    else:
                        kind = "outcome_worsened_despite_geometry"
        else:
            if delta["improved"]:
                notes.append("Mechanical milestone progress observed without outcome verification.")
            kind = "outcome_unavailable_geometry_only"

        assessments.append(
            CandidateAssessment(
                move=cand,
                mechanical_progress=delta,
                outcome=outcome_wire,
                unresolved=unresolved,
                assessment_kind=kind,
                notes=notes,
            )
        )
        board.pop()

    return {
        "technique_id": technique_id,
        "candidate_count": len(candidates),
        "scope": "Bounded generator — not exhaustive of all legal moves or forced maneuvers.",
        "shared_probe_budget": budget.to_wire() if budget is not None else None,
        "assessments": [a.to_wire() for a in assessments],
        "defensive_notes": [
            "Geometric availability of checks/counterplay ≠ proven defensive effectiveness.",
            "Sampled defensive responses do not establish that all defenses were considered.",
        ],
    }

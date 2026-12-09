"""Deterministic move classification (Phase 9B).

Ten visible classes + internal UNCLASSIFIED. Derives primary display class from
objective quality, expected-score loss, exceptional evidence, and book membership.
Does not invoke LLMs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import chess

from ..rules.exchange import ExchangeBudget
from ..skills.policy import classify_gap
from .evidence import PlyEvidence
from .methodology import (
    BAND_EXCELLENT_MAX,
    BAND_GOOD_MAX,
    BAND_INACCURACY_MAX,
    BAND_MISTAKE_MAX,
    BOOK_HIDE_GAP,
    BRILLIANT_MAX_GAP,
    DELTA,
    EPSILON,
    GREAT_MAX_PLAYED_GAP,
    GREAT_MIN_CANDIDATES_COMPARED,
    GREAT_MIN_LEGAL_MOVES,
    GREAT_MIN_SECOND_GAP,
    METHODOLOGY_VERSION,
    MISS_AVAILABLE_ADVANTAGE,
    MISS_BEST_MIN_EXPECTED,
    MISS_FORFEITED_FRACTION,
    MISS_MIN_OPPORTUNITY_SWING,
    MISS_MIN_PLAYED_GAP,
    MISS_PLAYED_MAX_EXPECTED,
    MISS_PRIOR_OPPONENT_MIN_GAP,
    ORDINARY_BOUNDARY_SLACK,
    BOUNDARY_SLACK,
    expected_score,
    score_to_mover_cp,
)
from .sacrifice import screen_sacrifice

VisibleClass = Literal[
    "brilliant",
    "great",
    "best",
    "excellent",
    "good",
    "inaccuracy",
    "mistake",
    "miss",
    "blunder",
    "book",
]
PrimaryClass = VisibleClass | Literal["unclassified"]

ORDINARY_ORDER = ("best", "excellent", "good", "inaccuracy", "mistake", "blunder")


@dataclass
class MoveClassification:
    ply: int
    primary: PrimaryClass
    ordinary: PrimaryClass | None
    review_verdict: str | None
    expected_score_loss: float | None
    cp_loss_estimate: int | None
    reason_codes: list[str] = field(default_factory=list)
    secondary: list[str] = field(default_factory=list)
    book: bool = False
    sacrifice: dict[str, Any] | None = None
    great: dict[str, Any] | None = None
    miss: dict[str, Any] | None = None
    forcedness: dict[str, Any] | None = None
    best_alternative: dict[str, Any] | None = None
    uncertainty: list[str] = field(default_factory=list)
    evidence_kind: str | None = None
    methodology_version: str = METHODOLOGY_VERSION

    def as_wire(self) -> dict[str, Any]:
        return {
            "ply": self.ply,
            "primary": self.primary,
            "ordinary": self.ordinary,
            "review_verdict": self.review_verdict,
            "expected_score_loss": self.expected_score_loss,
            "cp_loss_estimate": self.cp_loss_estimate,
            "reason_codes": self.reason_codes,
            "secondary": self.secondary,
            "book": self.book,
            "sacrifice": self.sacrifice,
            "great": self.great,
            "miss": self.miss,
            "forcedness": self.forcedness,
            "best_alternative": self.best_alternative,
            "uncertainty": self.uncertainty,
            "evidence_kind": self.evidence_kind,
            "methodology_version": self.methodology_version,
        }


def _gap_from_assessment(ev: PlyEvidence) -> tuple[float | None, str | None, list[str]]:
    """Compatible best−played expected-score loss (mover POV)."""
    pa = ev.played_assessment
    uncertainty: list[str] = []
    if pa is None or not ev.played_move_uci:
        return None, None, ["missing_assessment"]
    if pa.kind in ("terminal", "unavailable", "missing_incompatible"):
        return None, pa.kind, [f"assessment_kind:{pa.kind}"]
    if pa.best_score is None or pa.played_score is None:
        return None, pa.kind, ["incomplete_scores"]

    mover_is_white = ev.side_to_move == "white"
    gap = expected_score(score_to_mover_cp(pa.best_score, mover_is_white)) - expected_score(
        score_to_mover_cp(pa.played_score, mover_is_white)
    )
    # Negative gap ⇒ search instability / ranking inconsistency.
    if gap < -ORDINARY_BOUNDARY_SLACK:
        uncertainty.append("negative_estimated_loss_search_instability")
        gap = 0.0
    if ev.completeness in ("partial", "incomplete", "failed"):
        uncertainty.append(f"completeness:{ev.completeness}")
    if pa.kind == "root_restricted":
        uncertainty.append("root_restricted_comparison")
    return gap, pa.kind, uncertainty


def ordinary_from_gap(gap: float, *, engine_best: bool) -> VisibleClass:
    """Map expected-score loss to an ordinary quality class."""
    if engine_best:
        return "best"
    # Conservative near gates: prefer weaker label when within slack of upper bound.
    if gap < EPSILON + BOUNDARY_SLACK:
        return "excellent"
    if gap < BAND_EXCELLENT_MAX + ORDINARY_BOUNDARY_SLACK:
        return "excellent"
    if gap < BAND_GOOD_MAX + ORDINARY_BOUNDARY_SLACK:
        return "good"
    if gap < BAND_INACCURACY_MAX + ORDINARY_BOUNDARY_SLACK:
        return "inaccuracy"
    if gap < BAND_MISTAKE_MAX + ORDINARY_BOUNDARY_SLACK:
        return "mistake"
    return "blunder"


def _engine_preferred(ev: PlyEvidence) -> bool:
    pa = ev.played_assessment
    if not pa or not pa.played_uci or not pa.best_uci:
        return False
    return pa.played_uci == pa.best_uci


def _book_membership(ev: PlyEvidence) -> bool:
    opening = ev.opening or {}
    if opening.get("played_is_catalog_edge"):
        return True
    return False


def _second_best_gap(ev: PlyEvidence) -> float | None:
    if len(ev.candidates) < GREAT_MIN_CANDIDATES_COMPARED:
        return None
    mover_is_white = ev.side_to_move == "white"
    a = ev.candidates[0].score
    b = ev.candidates[1].score
    return expected_score(score_to_mover_cp(a, mover_is_white)) - expected_score(
        score_to_mover_cp(b, mover_is_white)
    )


def _legal_move_count(fen: str) -> int:
    try:
        return len(list(chess.Board(fen).legal_moves))
    except ValueError:
        return 0


def assess_great(ev: PlyEvidence, gap: float, engine_best: bool) -> dict[str, Any]:
    """Final Great eligibility (not screening).

    Requires near-best play (engine-preferred OR gap <= GREAT_MAX_PLAYED_GAP),
    at least two legal moves, and a compatible MultiPV best−second EP gap
    >= GREAT_MIN_SECOND_GAP. Incomplete candidate lists never claim uniqueness.
    """
    out: dict[str, Any] = {"eligible": False, "reasons": []}
    legal = _legal_move_count(ev.fen)
    out["legal_moves"] = legal
    if legal < GREAT_MIN_LEGAL_MOVES:
        out["reasons"].append("only_legal_move_excluded")
        return out
    near_best = engine_best or gap <= GREAT_MAX_PLAYED_GAP
    if not near_best:
        out["reasons"].append("played_not_near_best")
        return out
    if ev.completeness in ("failed", "incomplete"):
        out["reasons"].append("incomplete_search_evidence")
        return out
    second = _second_best_gap(ev)
    out["best_second_gap"] = second
    if second is None:
        out["reasons"].append("incomplete_candidate_coverage")
        return out
    if second < GREAT_MIN_SECOND_GAP:
        out["reasons"].append("not_uniquely_consequential")
        return out
    # Gap is among investigated MultiPV candidates only — not global uniqueness.
    out["eligible"] = True
    out["reasons"].append("unique_or_near_unique_strong_resource_among_candidates")
    out["scope"] = "investigated_multipv_candidates"
    return out


def assess_miss(
    ev: PlyEvidence,
    prev: PlyEvidence | None,
    gap: float,
) -> dict[str, Any]:
    out: dict[str, Any] = {"eligible": False, "reasons": []}
    if gap < MISS_MIN_PLAYED_GAP:
        out["reasons"].append("played_gap_below_miss_threshold")
        return out
    if prev is None or prev.played_assessment is None:
        out["reasons"].append("no_prior_opponent_move")
        return out
    # Prior ply is opponent's move (parent of current). Their expected-score loss.
    prev_gap, _, _ = _gap_from_assessment(prev)
    out["opponent_prior_gap"] = prev_gap
    if prev_gap is None or prev_gap < MISS_PRIOR_OPPONENT_MIN_GAP:
        out["reasons"].append("opponent_did_not_create_established_opportunity")
        return out

    pa = ev.played_assessment
    if not pa or not pa.best_score or not pa.played_score:
        out["reasons"].append("incomplete_scores")
        return out
    mover_is_white = ev.side_to_move == "white"
    best_es = expected_score(score_to_mover_cp(pa.best_score, mover_is_white))
    played_es = expected_score(score_to_mover_cp(pa.played_score, mover_is_white))
    out["best_expected"] = best_es
    out["played_expected"] = played_es
    mate_win = pa.best_score.get("type") == "mate" and int(pa.best_score.get("value") or 0) > 0
    if not mate_win and best_es < max(0.5 + MISS_AVAILABLE_ADVANTAGE, MISS_BEST_MIN_EXPECTED):
        out["reasons"].append("best_continuation_not_winning_enough")
        return out
    if not mate_win and played_es > MISS_PLAYED_MAX_EXPECTED:
        out["reasons"].append("played_retained_sufficient_advantage_not_miss")
        return out

    # Opportunity swing: compare current best to the position *before* the opponent moved.
    prior_score = prev.played_assessment.best_score or prev.evaluation
    if prior_score is None:
        out["reasons"].append("missing_prior_position_score")
        return out
    prior_es_for_mover = expected_score(score_to_mover_cp(prior_score, mover_is_white))
    swing = best_es - prior_es_for_mover
    out["opportunity_swing"] = swing
    out["prior_expected_for_mover"] = prior_es_for_mover
    if not mate_win and swing < MISS_MIN_OPPORTUNITY_SWING:
        out["reasons"].append("opponent_did_not_create_sufficient_new_opportunity")
        return out

    forfeited = best_es - played_es
    if best_es > played_es and forfeited >= MISS_FORFEITED_FRACTION * max(best_es - 0.5, gap):
        out["eligible"] = True
        out["reasons"].append("failed_to_exploit_opponent_created_opportunity")
        out["forfeited_expected"] = forfeited
    else:
        out["reasons"].append("forfeited_fraction_insufficient")
    # Preserving an overwhelming win while missing mate: optional non-Miss.
    if (
        pa.best_score.get("type") == "mate"
        and int(pa.best_score.get("value") or 0) > 0
        and pa.played_score.get("type") == "cp"
        and expected_score(score_to_mover_cp(pa.played_score, mover_is_white)) >= 0.90
    ):
        out["eligible"] = False
        out["reasons"].append("preserved_overwhelming_win_missed_mate_not_miss")
    return out


def assess_brilliant(ev: PlyEvidence, gap: float, engine_best: bool, board: chess.Board | None,
                     budget: ExchangeBudget | None = None) -> dict[str, Any]:
    """Final Brilliant eligibility after sacrifice screening.

    Screening (screen_sacrifice) only proposes candidates. Final award still needs:
    near-best objective quality, eligible material evidence, and non-failed search.
    The material result is local. Existing played/best scores gate objective
    quality; no new engine searches compare accepting and declining the offer.
    """
    out: dict[str, Any] = {"eligible": False, "reasons": [], "sacrifice": None}
    near_best = engine_best or gap <= BRILLIANT_MAX_GAP
    if not near_best:
        out["reasons"].append("not_near_best")
        return out
    if ev.completeness == "failed":
        out["reasons"].append("failed_search_evidence")
        return out
    if not ev.played_move_uci or board is None:
        out["reasons"].append("missing_board_or_move")
        return out
    try:
        move = chess.Move.from_uci(ev.played_move_uci)
    except ValueError:
        out["reasons"].append("bad_uci")
        return out
    pa = ev.played_assessment
    sac = screen_sacrifice(
        board,
        move,
        played_score=pa.played_score if pa else None,
        best_score=pa.best_score if pa else None,
        budget=budget,
    )
    out["sacrifice"] = sac
    if not sac.get("candidate") or not sac.get("eligible_brilliant_material"):
        out["reasons"].extend(sac.get("reasons") or ["sacrifice_screen_failed"])
        return out
    out["eligible"] = True
    out["reasons"].append("local_material_concession_near_best")
    return out


def classify_ply(
    ev: PlyEvidence,
    *,
    prev: PlyEvidence | None = None,
    board: chess.Board | None = None,
    exchange_budget: ExchangeBudget | None = None,
) -> MoveClassification:
    gap, kind, uncertainty = _gap_from_assessment(ev)
    book = _book_membership(ev)
    engine_best = _engine_preferred(ev)
    legal = _legal_move_count(ev.fen)
    forcedness = {
        "legal_moves": legal,
        "only_legal": legal == 1,
        "engine_preferred": engine_best,
        "candidate_count": len(ev.candidates),
    }

    best_alt = None
    pa = ev.played_assessment
    if pa and pa.best_uci and pa.best_uci != pa.played_uci:
        best_alt = {
            "uci": pa.best_uci,
            "san": pa.best_san,
            "score": pa.best_score,
        }
        if ev.candidates:
            c0 = ev.candidates[0]
            best_alt["pv_san"] = c0.pv_san[:8]
            best_alt["pv_uci"] = c0.pv_uci[:8]

    if gap is None:
        return MoveClassification(
            ply=ev.ply,
            primary="unclassified",
            ordinary=None,
            review_verdict=None,
            expected_score_loss=None,
            cp_loss_estimate=pa.cp_loss_estimate if pa else None,
            reason_codes=["insufficient_evidence"],
            secondary=["book"] if book else [],
            book=book,
            forcedness=forcedness,
            best_alternative=best_alt,
            uncertainty=uncertainty,
            evidence_kind=kind,
        )

    reviewed_is_best = engine_best or gap <= 0
    verdict, _ = classify_gap(gap, reviewed_is_best=reviewed_is_best)
    ordinary = ordinary_from_gap(gap, engine_best=engine_best)
    # Only-legal moves: still classify ordinary but mark forced; accuracy may exclude.
    if legal == 1:
        ordinary = "best" if engine_best or gap < EPSILON + BOUNDARY_SLACK else ordinary

    brilliant = assess_brilliant(ev, gap, engine_best, board, exchange_budget)
    great = assess_great(ev, gap, engine_best)
    miss = assess_miss(ev, prev, gap)

    reason_codes: list[str] = []
    secondary: list[str] = []
    primary: PrimaryClass = ordinary

    # Precedence:
    # unclassified already returned
    # brilliant > great > miss > book(if not meaningful deterioration) > ordinary
    if brilliant.get("eligible"):
        primary = "brilliant"
        reason_codes.extend(brilliant.get("reasons") or [])
        if ordinary != "best":
            secondary.append(ordinary)
    elif great.get("eligible"):
        primary = "great"
        reason_codes.extend(great.get("reasons") or [])
        secondary.append(ordinary)
    elif miss.get("eligible"):
        primary = "miss"
        reason_codes.extend(miss.get("reasons") or [])
        secondary.append(ordinary)
    elif book and gap < BOOK_HIDE_GAP:
        primary = "book"
        reason_codes.append("catalog_edge_from_parent")
        if ordinary != "best":
            secondary.append(ordinary)
    else:
        primary = ordinary
        if book:
            secondary.append("book")
            reason_codes.append("book_membership_secondary_due_to_deterioration")
        if ordinary == "best":
            reason_codes.append("engine_preferred_candidate")
        elif ordinary == "excellent":
            reason_codes.append("effectively_equal_or_tiny_loss")
        elif ordinary == "good":
            reason_codes.append("limited_expected_score_loss")
        elif ordinary == "inaccuracy":
            reason_codes.append("moderate_expected_score_loss")
        elif ordinary == "mistake":
            reason_codes.append("significant_expected_score_loss")
        elif ordinary == "blunder":
            reason_codes.append("severe_expected_score_loss")

    if legal == 1:
        reason_codes.append("only_legal_move")
        secondary.append("forced")

    return MoveClassification(
        ply=ev.ply,
        primary=primary,
        ordinary=ordinary,
        review_verdict=verdict,
        expected_score_loss=round(gap, 6),
        cp_loss_estimate=pa.cp_loss_estimate if pa else None,
        reason_codes=reason_codes,
        secondary=secondary,
        book=book,
        sacrifice=brilliant.get("sacrifice"),
        great={k: v for k, v in great.items() if k != "sacrifice"} if great else None,
        miss=miss,
        forcedness=forcedness,
        best_alternative=best_alt,
        uncertainty=uncertainty,
        evidence_kind=kind,
    )


def classify_game(
    plies: dict[int, PlyEvidence],
    *,
    boards: dict[int, chess.Board] | None = None,
) -> dict[int, MoveClassification]:
    out: dict[int, MoveClassification] = {}
    prev = None
    exchange_budget = ExchangeBudget()
    for ply in sorted(plies):
        ev = plies[ply]
        board = None if boards is None else boards.get(ply)
        out[ply] = classify_ply(ev, prev=prev, board=board, exchange_budget=exchange_budget)
        prev = ev
    return out

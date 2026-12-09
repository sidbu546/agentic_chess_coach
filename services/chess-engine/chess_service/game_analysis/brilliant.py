"""Brilliant evidence derived from existing same-root searches; no UCI or model calls."""

from __future__ import annotations

import chess

from ..rules.board import history
from ..rules.exchange import ExchangeBudget
from .evidence import PlyEvidence
from .methodology import (
    BRILLIANT_MAX_GAP,
    BRILLIANT_MAX_PRIOR_EXPECTED,
    BRILLIANT_MIN_AFTER_EXPECTED,
    DELTA,
    expected_score,
    score_to_mover_cp,
)
from .sacrifice import screen_sacrifice


def _valid_score(score):
    return (
        isinstance(score, dict)
        and score.get("type") in ("mate", "cp")
        and type(score.get("value")) is int
        and score.get("pov") == "white"
        and (score["type"] != "mate" or score["value"] != 0)
    )


def _complete(ev):
    return (
        ev is not None
        and ev.completeness == "complete"
        and ev.search.get("truncated") is False
        and bool(ev.provenance.get("search_id"))
        and all((ev.provenance.get("engine") or {}).get(k) for k in ("name", "version"))
        and bool(ev.provenance.get("config_id"))
    )


def _compatible_board(ev, board):
    start, moves = history(board)
    return (
        board.fen() == ev.fen
        and ev.side_to_move == chess.COLOR_NAMES[board.turn]
        and moves == ev.position.get("moves", [])
        and start == (ev.position.get("start_fen") or chess.STARTING_FEN)
    )


def _ranked(ev, board):
    """Keep only an intact, legal, ordered unrestricted root packet."""
    if (
        not _complete(ev)
        or not ev.candidates
        or not _compatible_board(ev, board)
        or ev.search.get("root_moves") is not None
        or len(ev.candidates)
        != min(ev.search.get("multipv", 0), board.legal_moves.count())
    ):
        return []
    seen = set()
    for rank, c in enumerate(ev.candidates, 1):
        try:
            move = board.parse_uci(c.uci)
        except ValueError:
            return []
        if (
            not move
            or c.rank != rank
            or c.uci in seen
            or not _valid_score(c.score)
            or c.depth <= 0
            or c.depth != ev.search.get("depth")
        ):
            return []
        seen.add(c.uci)
    scores = [score_to_mover_cp(c.score, board.turn) for c in ev.candidates]
    if any(a < b for a, b in zip(scores, scores[1:])):
        return []
    return ev.candidates


def _response_evidence(ev, child, board, move, accepts):
    after = board.copy(stack=True)
    after.push(move)
    replies = {m.uci() for m in after.legal_moves}
    out = {
        "legal_acceptances": sorted(accepts),
        "forced_acceptance": bool(replies) and replies <= accepts,
        "assessment": "uninvestigated",
        "concrete_consequence": None,
    }
    played = next((c for c in ev.candidates if c.uci == move.uci()), None)
    if (
        played
        and len(played.pv_uci) >= 2
        and played.pv_uci[0] == move.uci()
        and played.pv_uci[1] in replies
    ):
        out["parent_pv_reply"] = played.pv_uci[1]
    if (
        not _complete(child)
        or child.ply != ev.ply + 1
        or any(
            child.provenance.get(k) != ev.provenance.get(k)
            for k in ("config_id", "engine")
        )
    ):
        return out
    ranked = _ranked(child, after)
    if not ranked:
        return out
    best = ranked[0]
    out.update(
        child_search_id=child.provenance["search_id"],
        best_observed_reply=best.uci,
        best_reply_score=best.score,
        assessment=(
            "acceptance_ranked_first" if best.uci in accepts else "refusal_ranked_first"
        ),
    )
    accepting = next((c for c in ranked if c.uci in accepts), None)
    if accepting and accepting.score["type"] == "mate":
        out["concrete_consequence"] = {
            "source": "child_engine_mate_score",
            "reply": accepting.uci,
            "score": accepting.score,
        }
    other = next(
        (c for c in ranked if (c.uci in accepts) != (best.uci in accepts)), None
    )
    if other:
        out["compared_reply"] = {"uci": other.uci, "score": other.score}
        gap = expected_score(
            score_to_mover_cp(best.score, after.turn)
        ) - expected_score(score_to_mover_cp(other.score, after.turn))
        if gap > BRILLIANT_MAX_GAP and best.uci not in accepts:
            out["assessment"] = (
                "observed_acceptance_inferior"  # only the compared reply
            )
    return out


def assess_brilliant(
    ev: PlyEvidence,
    gap,
    engine_best,
    board: chess.Board | None,
    budget: ExchangeBudget | None = None,
    child: PlyEvidence | None = None,
):
    out = {
        "eligible": False,
        "reasons": [],
        "sacrifice": None,
        "additional_searches": 0,
        "uncertain": False,
        "additional_investigation_required": False,
    }

    def withhold(reason, uncertain=False):
        out["reasons"].append(reason)
        out["uncertain"] = uncertain
        out["additional_investigation_required"] = uncertain
        return out

    if board is None or not ev.played_move_uci or not _compatible_board(ev, board):
        return withhold("missing_compatible_board", True)
    try:
        move = board.parse_uci(ev.played_move_uci)
    except ValueError:
        return withhold("illegal_played_move", True)
    sac = screen_sacrifice(
        board, move, played_score=None, best_score=None, budget=budget
    )
    out["sacrifice"] = sac
    if not sac["candidate"]:
        return withhold(sac["status"], sac["status"] == "unresolved")
    if board.legal_moves.count() < 2:
        return withhold("only_legal_move")
    pa = ev.played_assessment
    if (
        not _complete(ev)
        or pa is None
        or pa.played_uci != move.uci()
        or not _valid_score(pa.best_score)
        or not _valid_score(pa.played_score)
    ):
        return withhold("missing_complete_objective_evidence", True)
    out["quality"] = {
        "source": pa.kind,
        "played": pa.played_score,
        "best": pa.best_score,
        "parent_search_id": ev.provenance["search_id"],
    }
    if gap is None or gap > BRILLIANT_MAX_GAP:
        return withhold("not_near_best")
    ranked = _ranked(ev, board)
    if pa.kind != "multipv_rank" or len(ranked) < 2:
        return withhold("insufficient_unrestricted_comparison", True)
    played = next((c for c in ranked if c.uci == pa.played_uci), None)
    if (
        not played
        or ranked[0].uci != pa.best_uci
        or ranked[0].score != pa.best_score
        or played.score != pa.played_score
    ):
        return withhold("inconsistent_parent_packet", True)
    local = next(x for x in sac["exchanges"] if x["after"]["target"] == sac["target"])
    reply = _response_evidence(
        ev, child, board, move, set(local["after"]["legal_acceptances"])
    )
    out["response"] = reply
    alternative = next(c for c in ranked if c.uci != played.uci)

    def chance(score):
        return expected_score(score_to_mover_cp(score, board.turn))

    quality, alt = chance(played.score), chance(alternative.score)
    margin = quality - alt
    out.update(
        alternative={
            "uci": alternative.uci,
            "san": alternative.san,
            "score": alternative.score,
        },
        prior_expected=chance(pa.best_score),
        played_expected=quality,
        alternative_expected=alt,
        decision_margin=margin,
        comparison_scope="unrestricted_parent_multipv",
    )
    if quality < BRILLIANT_MIN_AFTER_EXPECTED:
        return withhold("resulting_position_not_viable")
    if (
        "best_reply_score" in reply
        and chance(reply["best_reply_score"]) < BRILLIANT_MIN_AFTER_EXPECTED
    ):
        return withhold("child_evidence_conflicts_with_viability", True)
    if (
        played.score["type"] == "mate"
        and alternative.score["type"] == "mate"
        and alt > 0.5
    ):
        return withhold("alternative_also_mates")
    if alt >= BRILLIANT_MAX_PRIOR_EXPECTED:
        return withhold("alternative_also_decisive")
    if margin < DELTA or played.rank != 1 or not engine_best:
        return withhold("insufficient_decision_margin")
    out["eligible"] = True
    out["reasons"].append("new_material_offer_with_meaningful_parent_advantage")
    return out

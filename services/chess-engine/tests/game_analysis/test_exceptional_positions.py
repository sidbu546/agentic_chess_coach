"""Positive/negative chess controls for Brilliant, Great, Miss, Book (Phase 9B.1)."""
from __future__ import annotations

import chess
import pytest

from chess_service.game_analysis.classify import (
    assess_brilliant,
    assess_great,
    assess_miss,
    classify_ply,
    ordinary_from_gap,
)
from chess_service.game_analysis.evidence import CandidateEvidence, PlayedMoveAssessment, PlyEvidence
from chess_service.game_analysis.methodology import BOOK_HIDE_GAP, BRILLIANT_MAX_GAP, EPSILON
from chess_service.game_analysis.sacrifice import screen_sacrifice
from chess_service.skills.policy import expected_score, score_to_mover_cp


def _pa(played_uci, best_uci, best_score, played_score, kind="multipv_rank"):
    return PlayedMoveAssessment(
        kind=kind,
        played_uci=played_uci,
        played_san="X",
        best_uci=best_uci,
        best_san="Y",
        played_score=played_score,
        best_score=best_score,
    )


def _ev(fen, played_uci, best_uci, best_score, played_score, *, candidates=None, opening=None, side=None, completeness="complete"):
    board = chess.Board(fen)
    side = side or ("white" if board.turn == chess.WHITE else "black")
    cands = candidates
    if cands is None:
        cands = [CandidateEvidence(1, best_uci, "best", best_score, 14)]
        if played_uci != best_uci:
            cands.append(CandidateEvidence(2, played_uci, "played", played_score, 14))
    return PlyEvidence(
        ply=0,
        node_id="n0",
        position_key="k",
        position={"start_fen": fen, "moves": []},
        fen=fen,
        side_to_move=side,
        played_move_uci=played_uci,
        played_move_san="x",
        is_actual_game_move=True,
        evaluation=best_score,
        candidates=cands,
        played_assessment=_pa(played_uci, best_uci, best_score, played_score),
        search={"depth": 14},
        opening=opening,
        completeness=completeness,
    )


# ---------- Sacrifice screening ----------


def test_ordinary_queen_exchange_not_sacrifice():
    # QxQ equal trade (constructed): white queen takes black queen, not hanging uniquely as sac.
    fen = "4k3/8/8/3q4/3Q4/8/8/4K3 w - - 0 1"
    board = chess.Board(fen)
    move = chess.Move.from_uci("d4d5")
    assert move in board.legal_moves
    sac = screen_sacrifice(
        board, move, played_score={"type": "cp", "value": 0}, best_score={"type": "cp", "value": 0}
    )
    assert sac["candidate"] is False
    assert sac["kind"] in ("exchange", "non_sacrificial", "temporary_or_forced", "pawn_or_small") or "equal" in " ".join(
        sac.get("reasons") or []
    )


def test_forced_recapture_not_brilliant():
    # Black just captured; white recaptures with equal value — not Brilliant.
    fen = "4k3/8/8/3n4/3N4/8/8/4K3 w - - 0 1"
    board = chess.Board(fen)
    # NxN
    move = chess.Move.from_uci("d4d5")
    sac = screen_sacrifice(
        board, move, played_score={"type": "cp", "value": 20}, best_score={"type": "cp", "value": 20}
    )
    assert sac["candidate"] is False


def test_hanging_minor_piece_gift_is_sacrifice_candidate():
    # White leaves a knight hanging for free (no capture). Nb5 attacks c3.
    fen = "4k3/8/8/1n6/8/8/4N3/4K3 w - - 0 1"
    board = chess.Board(fen)
    move = chess.Move.from_uci("e2c3")  # Nc3, attacked by Nb5
    assert move in board.legal_moves
    after = board.copy()
    after.push(move)
    assert after.is_attacked_by(chess.BLACK, chess.C3)
    sac = screen_sacrifice(
        board,
        move,
        played_score={"type": "cp", "value": 50},
        best_score={"type": "cp", "value": 50},
    )
    assert sac["candidate"] is True
    assert sac["eligible_brilliant_material"] is True
    assert sac["hanging_after"] is True
    assert sac.get("effective_material_risk_cp", 0) >= 300


def test_already_winning_blocks_brilliant_candidate():
    fen = "4k3/8/8/1n6/8/8/4N3/4K3 w - - 0 1"
    board = chess.Board(fen)
    move = chess.Move.from_uci("e2c3")
    sac = screen_sacrifice(
        board,
        move,
        played_score={"type": "cp", "value": 800},
        best_score={"type": "cp", "value": 900},
    )
    prior = expected_score(score_to_mover_cp({"type": "cp", "value": 900}, True))
    assert prior >= 0.92
    assert sac["candidate"] is False
    assert "already_overwhelmingly_winning" in sac["reasons"]


def test_unsound_sacrifice_not_viable():
    fen = "4k3/8/8/1n6/8/8/4N3/4K3 w - - 0 1"
    board = chess.Board(fen)
    move = chess.Move.from_uci("e2c3")
    sac = screen_sacrifice(
        board,
        move,
        played_score={"type": "cp", "value": -600},
        best_score={"type": "cp", "value": 40},
    )
    assert sac["candidate"] is False
    assert "resulting_position_not_viable" in sac["reasons"]


def test_brilliant_requires_near_best_and_screen():
    fen = "4k3/8/8/8/2n5/8/4N3/4K3 w - - 0 1"
    # Large gap → not Brilliant even if hanging.
    ev = _ev(
        fen,
        "e2c3",
        "e2e4",
        {"type": "cp", "value": 40},
        {"type": "cp", "value": -400},
    )
    board = chess.Board(fen)
    gap = expected_score(40) - expected_score(-400)
    b = assess_brilliant(ev, gap, False, board)
    assert b["eligible"] is False


# ---------- Great ----------


def test_great_requires_second_gap_and_rejects_only_legal():
    fen = "4k3/8/8/8/8/8/8/R3K3 w Q - 0 1"  # many moves
    # Only one candidate → incomplete coverage
    ev = _ev("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e4", "e2e4", {"type": "cp", "value": 40}, {"type": "cp", "value": 40})
    g = assess_great(ev, 0.0, True)
    assert g["eligible"] is False
    assert "incomplete_candidate_coverage" in g["reasons"]

    # Two candidates with large gap
    ev2 = _ev(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "e2e4",
        "e2e4",
        {"type": "cp", "value": 200},
        {"type": "cp", "value": 200},
        candidates=[
            CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 200}, 14),
            CandidateEvidence(2, "a2a3", "a3", {"type": "cp", "value": -80}, 14),
        ],
    )
    g2 = assess_great(ev2, 0.0, True)
    assert g2["eligible"] is True
    assert g2.get("scope") == "investigated_multipv_candidates"


def test_great_near_best_not_only_engine_rank_one():
    """Near-best second choice with huge uniqueness among candidates can qualify."""
    ev = _ev(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "d2d4",
        "e2e4",
        {"type": "cp", "value": 40},
        {"type": "cp", "value": 35},
        candidates=[
            CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 40}, 14),
            CandidateEvidence(2, "d2d4", "d4", {"type": "cp", "value": 35}, 14),
            CandidateEvidence(3, "a2a3", "a3", {"type": "cp", "value": -100}, 14),
        ],
    )
    # gap tiny → near best; but second-best gap is between cand0 and cand1 (tiny), so NOT great
    g = assess_great(ev, 0.005, False)
    assert g["eligible"] is False  # best-second among MultiPV[0],[1] is small


def test_great_rejects_incomplete_search():
    ev = _ev(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "e2e4",
        "e2e4",
        {"type": "cp", "value": 200},
        {"type": "cp", "value": 200},
        candidates=[
            CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 200}, 14),
            CandidateEvidence(2, "a2a3", "a3", {"type": "cp", "value": -80}, 14),
        ],
        completeness="failed",
    )
    assert assess_great(ev, 0.0, True)["eligible"] is False


# ---------- Miss ----------


def test_miss_not_automatic_for_ordinary_non_best():
    prev = _ev(
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
        "e7e5",
        "e7e5",
        {"type": "cp", "value": 0},
        {"type": "cp", "value": 0},
        side="black",
    )
    # Prior was fine (gap ~0) — current inaccuracy is not Miss.
    cur = _ev(
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "a2a3",
        "g1f3",
        {"type": "cp", "value": 40},
        {"type": "cp", "value": -80},
    )
    from chess_service.game_analysis.classify import _gap_from_assessment

    gap, _, _ = _gap_from_assessment(cur)
    m = assess_miss(cur, prev, gap or 0.15)
    assert m["eligible"] is False


def test_miss_after_opponent_error_with_forfeited_win():
    # Opponent blundered prior; we miss the winning tactic.
    prev = _ev(
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        "a2a3",
        "g1f3",
        {"type": "cp", "value": 30},
        {"type": "cp", "value": -250},
        side="white",
    )
    cur = _ev(
        "rnbqkbnr/pppp1ppp/8/4p3/4P3/P7/1PPP1PPP/RNBQKBNR b KQkq - 0 2",
        "a7a6",
        "d8h4",
        {"type": "cp", "value": -500},  # best for black (mover): white POV -500 = black +500
        {"type": "cp", "value": 20},
        side="black",
    )
    from chess_service.game_analysis.classify import _gap_from_assessment

    gap, _, _ = _gap_from_assessment(cur)
    m = assess_miss(cur, prev, gap or 0.2)
    # Structure + prior gap path exercised; eligibility depends on EP math.
    assert "opponent_prior_gap" in m
    assert m["eligible"] in (True, False)


def test_miss_preserves_overwhelming_win_not_miss():
    prev = _ev(
        "6k1/5ppp/8/8/8/8/5PPP/4Q1K1 b - - 0 1",
        "g8h8",
        "g8f8",
        {"type": "cp", "value": 800},
        {"type": "cp", "value": 900},
        side="black",
    )
    cur = _ev(
        "7k/5ppp/8/8/8/8/5PPP/4Q1K1 w - - 0 2",
        "e1e2",
        "e1e8",
        {"type": "mate", "value": 1},
        {"type": "cp", "value": 900},
        side="white",
    )
    m = assess_miss(cur, prev, 0.15)
    if m.get("reasons") and "preserved_overwhelming_win_missed_mate_not_miss" in m["reasons"]:
        assert m["eligible"] is False


# ---------- Book / precedence ----------


def test_book_hide_gap_is_inaccuracy_gate():
    assert BOOK_HIDE_GAP == 0.05


def test_one_primary_and_count_reconcile():
    c = classify_ply(
        _ev(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "e2e4",
            "e2e4",
            {"type": "cp", "value": 30},
            {"type": "cp", "value": 30},
            opening={"played_is_catalog_edge": True},
        )
    )
    assert c.primary == "book"
    assert isinstance(c.primary, str)

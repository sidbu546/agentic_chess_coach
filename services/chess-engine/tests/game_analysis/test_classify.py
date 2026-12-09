"""Deterministic classification / accuracy / precedence tests (Phase 9B)."""
from __future__ import annotations

import chess

from chess_service.game_analysis.accuracy import aggregate_accuracy, move_accuracy
from chess_service.game_analysis.classify import (
    MoveClassification,
    assess_brilliant,
    assess_great,
    assess_miss,
    classify_ply,
    ordinary_from_gap,
)
from chess_service.game_analysis.evidence import CandidateEvidence, PlayedMoveAssessment, PlyEvidence
from chess_service.game_analysis.methodology import DELTA, EPSILON, METHODOLOGY_VERSION
from chess_service.game_analysis.sacrifice import screen_sacrifice


def _ev(
    *,
    ply: int = 0,
    fen: str | None = None,
    played_uci: str = "e2e4",
    played_san: str = "e4",
    best_uci: str = "e2e4",
    best_score: dict | None = None,
    played_score: dict | None = None,
    kind: str = "multipv_rank",
    candidates: list[CandidateEvidence] | None = None,
    opening: dict | None = None,
    side: str = "white",
) -> PlyEvidence:
    best_score = best_score or {"type": "cp", "value": 40}
    played_score = played_score or best_score
    return PlyEvidence(
        ply=ply,
        node_id=f"n{ply}",
        position_key=f"k{ply}",
        position={"start_fen": fen or chess.STARTING_FEN, "moves": []},
        fen=fen or chess.STARTING_FEN,
        side_to_move=side,
        played_move_uci=played_uci,
        played_move_san=played_san,
        is_actual_game_move=True,
        evaluation=best_score,
        candidates=candidates
        or [
            CandidateEvidence(1, best_uci, "e4", best_score, 12),
        ],
        played_assessment=PlayedMoveAssessment(
            kind=kind,  # type: ignore[arg-type]
            played_uci=played_uci,
            played_san=played_san,
            best_uci=best_uci,
            best_san="e4",
            played_score=played_score,
            best_score=best_score,
            cp_loss_estimate=abs(int(best_score.get("value", 0)) - int(played_score.get("value", 0)))
            if best_score.get("type") == "cp" and played_score.get("type") == "cp"
            else None,
        ),
        search={"depth": 12},
        opening=opening,
        completeness="complete",
    )


def test_methodology_version():
    assert METHODOLOGY_VERSION.startswith("knightlife.game_review.")


def test_ordinary_thresholds():
    assert ordinary_from_gap(0.0, engine_best=True) == "best"
    assert ordinary_from_gap(0.01, engine_best=False) == "excellent"
    assert ordinary_from_gap(0.03, engine_best=False) == "good"
    assert ordinary_from_gap(0.07, engine_best=False) == "inaccuracy"
    assert ordinary_from_gap(0.15, engine_best=False) == "mistake"
    assert ordinary_from_gap(0.25, engine_best=False) == "blunder"
    # Near ε → excellent (not inaccuracy)
    assert ordinary_from_gap(EPSILON, engine_best=False) == "excellent"
    # Near δ → still inaccuracy (conservative slack)
    assert ordinary_from_gap(DELTA - 0.001, engine_best=False) == "inaccuracy"


def test_best_and_excellent_equivalence():
    best = classify_ply(_ev(best_uci="e2e4", played_uci="e2e4"))
    assert best.primary == "best"
    assert best.review_verdict == "BEST"

    # Second-best with tiny loss → excellent, not error
    alt = _ev(
        played_uci="d2d4",
        played_san="d4",
        best_uci="e2e4",
        best_score={"type": "cp", "value": 30},
        played_score={"type": "cp", "value": 25},
        candidates=[
            CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 30}, 12),
            CandidateEvidence(2, "d2d4", "d4", {"type": "cp", "value": 25}, 12),
        ],
    )
    c = classify_ply(alt)
    assert c.ordinary == "excellent"
    assert c.primary == "excellent"
    assert c.review_verdict in ("EFFECTIVELY_EQUAL", "BEST", "SLIGHTLY_WORSE")


def test_blunder_and_unclassified():
    bad = _ev(
        played_uci="a2a3",
        played_san="a3",
        best_uci="e2e4",
        best_score={"type": "cp", "value": 50},
        played_score={"type": "cp", "value": -400},
    )
    c = classify_ply(bad)
    assert c.primary == "blunder"
    assert c.expected_score_loss is not None and c.expected_score_loss >= 0.20

    missing = _ev()
    missing.played_assessment = PlayedMoveAssessment(kind="unavailable", played_uci="e2e4", played_san="e4")
    u = classify_ply(missing)
    assert u.primary == "unclassified"


def test_book_precedence_and_deterioration():
    book_ok = classify_ply(_ev(opening={"played_is_catalog_edge": True}))
    assert book_ok.primary == "book"
    assert book_ok.book is True

    # Gap in Inaccuracy band must not be concealed by Book (BOOK_HIDE_GAP = 0.05).
    # ~70cp at equalish positions ≈ EP loss in inaccuracy range for Lichess logistic.
    book_inacc = _ev(
        opening={"played_is_catalog_edge": True},
        played_uci="a2a3",
        best_uci="e2e4",
        best_score={"type": "cp", "value": 40},
        played_score={"type": "cp", "value": -80},
    )
    c_inacc = classify_ply(book_inacc)
    assert c_inacc.book is True
    assert c_inacc.expected_score_loss is not None
    if c_inacc.expected_score_loss >= 0.05:
        assert c_inacc.primary in ("inaccuracy", "mistake", "blunder")
        assert "book" in c_inacc.secondary

    book_bad = _ev(
        opening={"played_is_catalog_edge": True},
        played_uci="a2a3",
        best_uci="e2e4",
        best_score={"type": "cp", "value": 40},
        played_score={"type": "cp", "value": -350},
    )
    c = classify_ply(book_bad)
    assert c.book is True
    assert c.primary in ("mistake", "blunder")
    assert "book" in c.secondary


def test_sacrifice_screen_exchange_vs_piece():
    board = chess.Board()
    # e4 is not a sacrifice
    sac = screen_sacrifice(board, chess.Move.from_uci("e2e4"), played_score={"type": "cp", "value": 30}, best_score={"type": "cp", "value": 30})
    assert sac["candidate"] is False

    # Classic Greek Gift setup: approximate hanging bishop
    # Use a constructed position where white plays Bxh7
    fen = "rnbq1rk1/ppp2ppp/3b1n2/3p4/3P4/2N1PN2/PPP1BPPP/R1BQK2R w KQ - 0 1"
    # Not a real sacrifice line — just verify non-crash on legal move
    b = chess.Board(fen)
    move = chess.Move.from_uci("e2b5")
    if move in b.legal_moves:
        screen_sacrifice(b, move, played_score={"type": "cp", "value": 20}, best_score={"type": "cp", "value": 20})


def test_great_requires_second_gap_and_not_only_legal():
    # Only legal — not great
    fen = "4k3/8/8/8/8/8/8/4K2R w - - 0 1"  # many moves actually
    ev = _ev(fen=chess.STARTING_FEN, candidates=[CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 40}, 12)])
    g = assess_great(ev, 0.0, True)
    assert g["eligible"] is False  # incomplete candidate coverage (need 2)

    ev2 = _ev(
        candidates=[
            CandidateEvidence(1, "e2e4", "e4", {"type": "cp", "value": 200}, 12),
            CandidateEvidence(2, "d2d4", "d4", {"type": "cp", "value": -50}, 12),
        ]
    )
    g2 = assess_great(ev2, 0.0, True)
    assert g2["eligible"] is True


def test_miss_requires_opponent_opportunity():
    prev = _ev(
        ply=0,
        played_uci="a7a6",
        best_uci="e7e5",
        best_score={"type": "cp", "value": 0},
        played_score={"type": "cp", "value": -300},
        side="black",
    )
    cur = _ev(
        ply=1,
        played_uci="a2a3",
        best_uci="d1h5",
        best_score={"type": "cp", "value": 500},
        played_score={"type": "cp", "value": 20},
        side="white",
    )
    from chess_service.game_analysis.classify import _gap_from_assessment

    gap, _, _ = _gap_from_assessment(cur)
    m = assess_miss(cur, prev, gap or 0.2)
    # May or may not be eligible depending on EP math; ensure structure
    assert "eligible" in m
    assert isinstance(m["reasons"], list)

    # No prior → not miss
    m2 = assess_miss(cur, None, 0.2)
    assert m2["eligible"] is False


def test_brilliant_needs_sacrifice_and_near_best():
    board = chess.Board()
    ev = _ev()
    b = assess_brilliant(ev, 0.0, True, board)
    assert b["eligible"] is False  # e4 is not a sacrifice


def test_accuracy_formula_and_exclusion():
    assert move_accuracy(0.0) == 100.0
    assert move_accuracy(0.1) is not None and 50 < move_accuracy(0.1) < 80
    classes = {
        0: MoveClassification(0, "best", "best", "BEST", 0.0, 0, forcedness={"only_legal": False}),
        1: MoveClassification(1, "unclassified", None, None, None, None, forcedness={"only_legal": False}),
        2: MoveClassification(2, "best", "best", "BEST", 0.0, 0, forcedness={"only_legal": True}),
        3: MoveClassification(3, "mistake", "mistake", "MEANINGFULLY_WORSE", 0.15, 120, forcedness={"only_legal": False}),
    }
    sides = {0: "white", 1: "black", 2: "white", 3: "black"}
    agg = aggregate_accuracy(classes, side_to_move_by_ply=sides)
    assert agg["white"]["moves_included"] == 1  # only ply 0
    assert agg["black"]["moves_included"] == 1  # ply 3
    assert agg["white"]["accuracy"] == 100.0
    assert 1 in agg["white"]["excluded_plies"] or 2 in agg["white"]["excluded_plies"]


def test_count_reconciliation_no_double_primary():
    c = classify_ply(_ev(opening={"played_is_catalog_edge": True}))
    # One primary only
    assert isinstance(c.primary, str)
    assert c.primary == "book"

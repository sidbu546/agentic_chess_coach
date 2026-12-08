"""Integration tests for /v1/analyze-strategy (Phase 6D.3)."""
from __future__ import annotations

import chess
import pytest

from chess_service.rules.structure import is_passed_pawn, pawn_islands, structure_snapshot
from chess_service.skills.strategic_reasoning import analyze_strategy

OPEN_H = "4k3/4p3/8/8/8/8/4P3/4K2R w K - 0 1"
ISOLATED = "4k3/8/8/3p4/8/8/3P1P2/4K3 w - - 0 1"
START = chess.STARTING_FEN
BREAK_FAIL = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"

pytestmark = pytest.mark.usefixtures("engine_pool")


def test_structure_primitives_deterministic():
    board = chess.Board(ISOLATED)
    snap = structure_snapshot(board)
    assert "d5" in snap["black"]["isolated"] or "d4" in [chess.square_name(s) for s in board.pieces(chess.PAWN, chess.BLACK)]
    assert pawn_islands(board, chess.WHITE)


def test_open_file_assessment(engine_pool):
    board = chess.Board(OPEN_H)
    out = analyze_strategy(board, engine_pool, objective="assess_opportunities")
    assert out["budget"]["name"] == "strategic_reasoning"
    files = out["positional_facts"]["open_files"]
    assert any(f.get("file") == "h" and f.get("kind") == "open" for f in files)
    assert out["opportunities"] or out["plans"]
    for p in out["plans"]:
        assert p.get("forcedness_claim") == "none"


def test_compare_alternatives_start(engine_pool):
    board = chess.Board(START)
    out = analyze_strategy(
        board,
        engine_pool,
        objective="compare_alternatives",
        candidate_move="e2e4",
        comparison_move="d2d4",
        strategic_hypothesis="central space vs solid development",
    )
    assert len(out["plans"]) >= 1
    plan = out["plans"][0]
    assert plan["evidence_level"] in (
        "engine_supported_viability", "plan_proposed", "supported_in_scope", "unresolved",
    )
    assert plan["structural_changes"] is not None


def test_pawn_break_investigation(engine_pool):
    board = chess.Board(BREAK_FAIL)
    out = analyze_strategy(
        board, engine_pool, objective="investigate_pawn_break", candidate_move="d2d4",
        strategic_hypothesis="central break",
    )
    assert out["plans"]
    assert out["plans"][0]["candidate_first_moves"]


def test_http_analyze_strategy(client):
    body = {
        "position": {"start_fen": OPEN_H, "moves": []},
        "objective": "assess_opportunities",
        "candidate_move": None,
        "comparison_move": None,
        "strategic_hypothesis": "open file",
        "focus_squares": None,
    }
    r = client.post("/v1/analyze-strategy", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "0.4.0"
    assert data["budget"]["name"] == "strategic_reasoning"

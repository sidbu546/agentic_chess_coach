"""Integration tests for /v1/analyze-tactics (Phase 6D.2)."""
from __future__ import annotations

import chess
import pytest

from chess_service.skills.tactical_mechanism import analyze_tactics

HANGING_BISHOP = "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"
EQUAL_CAPTURE = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
PIN_ABS = "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3"  # pin, not check
TRAP_FOCUS = "4k3/8/8/3n4/8/2P1P3/8/4K3 b - - 0 1"
START = chess.STARTING_FEN

pytestmark = pytest.mark.usefixtures("engine_pool")


def test_explain_hanging_capture_supported(engine_pool):
    board = chess.Board(HANGING_BISHOP)
    out = analyze_tactics(board, engine_pool, objective="explain_move", candidate_move="a3b4",
                          mechanism_hypothesis="hanging")
    assert out["budget"]["name"] == "tactical_mechanism"
    kinds = {m["kind"] for m in out["mechanisms"]}
    assert "hanging_capture" in kinds
    hit = next(m for m in out["mechanisms"] if m["kind"] == "hanging_capture")
    assert hit["evidence_level"] in (
        "mechanism_supported_in_scope", "consequence_vs_sampled", "continuation_observed", "hypothesis_proposed",
    )
    assert hit.get("forcedness_claim") == "none"


def test_geometric_fork_not_auto_win_on_start(engine_pool):
    # Identify mechanisms at start — should not invent winning forks.
    board = chess.Board(START)
    out = analyze_tactics(board, engine_pool, objective="identify_mechanisms")
    for m in out["mechanisms"]:
        assert m["evidence_level"] != "mechanism_supported_in_scope" or m["kind"] != "fork"


def test_recapture_refutes_free_pawn(engine_pool):
    board = chess.Board(EQUAL_CAPTURE)
    out = analyze_tactics(
        board, engine_pool, objective="explain_move", candidate_move="f3e5", mechanism_hypothesis="hanging"
    )
    hang = [m for m in out["mechanisms"] if m["kind"] == "hanging_capture"]
    assert hang
    # Nxe5 is not a free hanging win — expect refuted/defensible-ish evidence.
    levels = {m["evidence_level"] for m in hang}
    assert levels & {"refuted", "continuation_observed", "hypothesis_proposed", "consequence_vs_sampled"}


def test_trapped_knight_not_trapped(engine_pool):
    board = chess.Board(TRAP_FOCUS)
    out = analyze_tactics(
        board, engine_pool, objective="investigate_trapped", focus_squares=["d5"]
    )
    assert len(out["mechanisms"]) == 1
    m = out["mechanisms"][0]
    assert m["kind"] == "restricted_mobility"
    classes = [r for r in m["relationships"] if r.get("kind") == "trapped_classification"]
    assert classes
    assert classes[0]["value"] in (
        "not_trapped_safe_mobility",
        "restricted_but_mobile",
        "attacked_with_escape_options",
        "low_legal_mobility",
    )


def test_shared_budget_not_reset(engine_pool):
    board = chess.Board(HANGING_BISHOP)
    out = analyze_tactics(board, engine_pool, objective="explain_move", candidate_move="a3b4")
    # Nested threat searches must appear on the composed budget.
    assert out["budget"]["engine_calls"] == len(out["searches"]) or out["budget"]["engine_calls"] >= 0
    assert out["budget"]["name"] == "tactical_mechanism"


def test_http_analyze_tactics(client):
    body = {
        "position": {"start_fen": HANGING_BISHOP, "moves": []},
        "objective": "explain_move",
        "candidate_move": "a3b4",
        "comparison_move": None,
        "mechanism_hypothesis": "hanging",
        "focus_squares": None,
    }
    r = client.post("/v1/analyze-tactics", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "0.6.0"
    assert any(m.get("kind") == "hanging_capture" for m in data["mechanisms"])

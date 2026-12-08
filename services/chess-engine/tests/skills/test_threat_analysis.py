"""Integration tests for Threat Analysis skill / /v1/analyze-threats."""
from __future__ import annotations

import chess
import pytest

from chess_service.skills.threat_analysis import analyze_threats

# 1. Immediate material threat: hanging bishop on b4
HANGING_BISHOP = "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"
# 2. Mating threat: scholar mate-in-1
SCHOLAR = "r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4"
# Wait — after Qxf7 white mates; for white to move mate-in-1 use before Qxf7:
SCHOLAR_WHITE = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
# 3. Attacked but defended: Italian Nf3 attacks e5, defended by Nc6/pawn
ITALIAN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
# 5. Equal capture invalidated by recapture: start — Nxe5? not hanging. Use BxN where defender recaptures.
# After 1.e4 e5 2.Nf3 Nc6 3.Bc4 Nf6 4.Ng5 — Nxf7 looks winning but... use classic: Bxf7+ Kxf7.
# Better: unprotected-looking capture that SEE fails — White Qxh7 on open file with rook protecting.
# Constructed: white queen takes protected pawn.
PROTECTED_PAWN = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"  # no queen capture
# Use: Black knight on c6 protected; white bishop can take? From Italian Bc4 doesn't attack Nc6.
# Position: White to take on e5 with Nf3 — e5 is defended by Nc6 and d-pawn? After e4 e5 Nf3 Nc6, Nxe5 is met by Nxe5.
EQUAL_CAPTURE = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
# 10. Quiet start — no concrete hanging/check threat for white
START = chess.STARTING_FEN
# 11. Geometric vs legal: pinned knight still "attacks" geometrically
PINNED = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R b KQkq - 0 5"

pytestmark = pytest.mark.usefixtures("engine_pool")


def test_hanging_bishop_capture_supported(engine_pool):
    board = chess.Board(HANGING_BISHOP)
    out = analyze_threats(board, engine_pool, objective="immediate_opportunities")
    assert out["budget"]["name"] == "threat_analysis"
    ucis = {(t.get("candidate") or {}).get("uci") for t in out["threats"]}
    assert "a3b4" in ucis
    hit = next(t for t in out["threats"] if (t.get("candidate") or {}).get("uci") == "a3b4")
    assert hit["mover_material_gain_cp"] >= 300
    assert hit["status"] in ("supported_vs_sampled_defenses", "defensible", "supported")
    assert hit.get("forcedness_claim") == "none"
    assert hit.get("consequence_kind") in (
        "consequence_vs_sampled_defenses", "mate", "unresolved_outcome",
    )
    assert hit["severity"] in (
        "concrete_material_loss_threat",
        "significant_tactical_opportunity",
        "defensible_threat",
        "immediate_mate_threat",
    )


def test_mate_in_one_detected(engine_pool):
    board = chess.Board(SCHOLAR_WHITE)
    out = analyze_threats(board, engine_pool, objective="immediate_opportunities")
    mates = [t for t in out["threats"] if t.get("mate")]
    assert mates, out["threats"]
    assert any((t.get("candidate") or {}).get("uci") == "h5f7" for t in mates)


def test_defended_e5_not_free_material(engine_pool):
    board = chess.Board(EQUAL_CAPTURE)
    out = analyze_threats(board, engine_pool, objective="investigate_candidate", candidate_move="f3e5")
    assert len(out["threats"]) == 1
    t = out["threats"][0]
    # After Nxe5 Nxe5, white does not keep a free knight — defenses should collapse the gain.
    assert t["status"] in ("defensible", "refuted_or_defended", "no_concrete_threat", "unresolved")
    assert t.get("mover_material_gain_cp", 0) >= 100  # temporary capture
    if t.get("defenses_investigated"):
        assert any(d.get("classification") == "viable_defense" for d in t["defenses_investigated"]) or any(
            d.get("mover_net_cp_vs_root", 999) <= 50 for d in t["defenses_investigated"]
        )


def test_game_over_rejected(engine_pool):
    board = chess.Board("r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4")
    assert board.is_checkmate()
    from chess_service.errors import ContractError

    with pytest.raises(ContractError):
        analyze_threats(board, engine_pool, objective="opponent_pressure")


def test_opponent_pressure_in_check(engine_pool):
    board = chess.Board("4k3/8/8/8/8/8/4R3/4K3 b - - 0 1")
    assert board.is_check()
    out = analyze_threats(board, engine_pool, objective="opponent_pressure")
    assert any(t.get("kind") == "in_check" for t in out["threats"])
    assert "Not used" in out["semantics"]["hypothetical_pass"]


def test_start_no_concrete_hanging_threat_required(engine_pool):
    board = chess.Board(START)
    out = analyze_threats(board, engine_pool, objective="immediate_opportunities")
    # May find checks/captures that don't win; should not claim free hanging pieces.
    for t in out["threats"]:
        if t.get("candidate_kind") == "capture_hanging":
            pytest.fail(f"unexpected hanging capture at start: {t}")


def test_after_move_prefix(engine_pool):
    board = chess.Board(HANGING_BISHOP)
    out = analyze_threats(board, engine_pool, objective="after_move", proposed_move="a3b4")
    assert out["analysis_position_prefix"]
    assert out["analysis_position_prefix"][0]["uci"] == "a3b4"


def test_http_analyze_threats(client):
    body = {
        "position": {"start_fen": HANGING_BISHOP, "moves": []},
        "objective": "immediate_opportunities",
        "proposed_move": None,
        "candidate_move": None,
        "focus_squares": None,
    }
    r = client.post("/v1/analyze-threats", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "0.4.0"
    assert any((t.get("candidate") or {}).get("uci") == "a3b4" for t in data["threats"])

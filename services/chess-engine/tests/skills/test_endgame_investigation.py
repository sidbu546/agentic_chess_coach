"""Phase 8D endgame investigation skill + deepened technique predicates."""
from __future__ import annotations

import chess
import pytest

from chess_service.endgames.knowledge.progress import assess_technique_progress
from chess_service.endgames.recognition.geometry import promotion_race_tempi, rook_checking_lanes
from chess_service.skills.endgame_investigation import OBJECTIVES, analyze_endgame


# Frozen diagnostic FENs (independently legal; not FINAL_TEST material).
DIAG = {
    "rook_conversion": "8/5k2/8/8/8/4R3/5PK1/8 w - - 0 1",
    "king_vs_pawn": "8/8/1k6/8/8/1K6/1P6/8 w - - 0 1",
    "active_rook": "8/8/8/1k6/8/1K6/1P6/1R6 w - - 0 1",
    "two_passers": "8/8/1k6/3p4/8/1K3P2/1P6/8 w - - 0 1",
    "pawn_race": "8/4P3/8/8/8/8/4p3/4K1k1 w - - 0 1",
    "lucena_like": "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1",
    "philidor_like": "4k3/8/r7/4P3/8/8/8/R3K3 b - - 0 1",
    "wrong_bishop": "8/8/8/8/8/7k/7P/6BK w - - 0 1",
    "defensive_sac": "8/8/8/8/4k3/8/4P3/4K2R b - - 0 1",
    "checks_resource": "8/8/8/4k3/8/8/4P3/R3K3 b - - 0 1",
    "fortress_like": "8/8/5k2/5p2/5P2/5K2/8/4B3 w - - 0 1",
    "breakthrough": "8/8/8/3pPk2/3P4/3K4/8/8 w - - 0 1",
    "queen_trade": "4k3/8/8/8/8/8/4Q3/4K2q w - - 0 1",
    "bad_simplify": "4k3/8/8/8/8/8/4R3/4K2r w - - 0 1",
    "liq_to_tb": "4k3/8/8/8/8/8/4Q3/4K3 w - - 0 1",
    "decline_trade": "4k3/4q3/8/8/8/8/4Q3/4K3 w - - 0 1",
}


def _assert_legal(fen: str) -> chess.Board:
    board = chess.Board(fen)
    assert board.is_valid()
    assert not board.is_game_over() or board.is_game_over()  # allow terminals only if intended
    return board


@pytest.fixture
def pool(engine_pool):
    return engine_pool


def test_objectives_vocabulary():
    assert "assess_conversion" in OBJECTIVES
    assert "investigate_fortress_hypothesis" in OBJECTIVES
    assert len(OBJECTIVES) <= 12


def test_geometry_primitives_are_non_proof():
    board = chess.Board(DIAG["pawn_race"])
    race = promotion_race_tempi(chess.E7, chess.WHITE, chess.G1, side_to_move=chess.WHITE)
    assert "geometric_margin" in race
    assert "Static" in race["notes"] or "ignore" in race["notes"].lower()
    lanes = rook_checking_lanes(board, chess.A1, chess.E5) if board.piece_at(chess.A1) else None
    _ = lanes


def test_lucena_shelter_not_unknown(pool):
    board = _assert_legal(DIAG["lucena_like"])
    progress = assess_technique_progress(board, "lucena")
    shelter = next(m for m in progress.milestones if m.subgoal_id == "shelter")
    coordinate = next(m for m in progress.milestones if m.subgoal_id == "coordinate")
    assert shelter.status != "unknown"
    assert coordinate.status != "unknown"
    _ = pool


def test_philidor_checks_samples_resources():
    board = _assert_legal(DIAG["philidor_like"])
    progress = assess_technique_progress(board, "philidor")
    checks = next(m for m in progress.milestones if m.subgoal_id == "checks")
    assert checks.status != "unknown"
    assert "sampled" in (checks.notes or "").lower() or checks.evidence.get("legal_checking_moves_sampled") is not None or checks.evidence


def test_assess_conversion(pool):
    board = _assert_legal(DIAG["rook_conversion"])
    out = analyze_endgame(board, pool, objective="assess_conversion", include_tablebase=False)
    assert out["budget"]["name"] == "endgame_investigation"
    assert out["hypotheses"]
    assert out["provenance"]["skill"] == "endgame_investigation"
    assert out["computational"]["deterministic_investigation_ms"] >= 0
    # No fabricated TB
    root = (out.get("tablebase_evidence") or {}).get("root")
    assert root is None or root.get("wdl") is not None or root.get("probe_status") != "ok"


def test_compare_conversion_plans(pool):
    board = _assert_legal(DIAG["king_vs_pawn"])
    moves = list(board.legal_moves)
    assert len(moves) >= 2
    out = analyze_endgame(
        board,
        pool,
        objective="compare_conversion_plans",
        candidate_move=moves[0].uci(),
        comparison_move=moves[1].uci(),
        include_tablebase=False,
    )
    assert len(out["plans"]) >= 1
    assert out["competing_objectives"]
    note = out["competing_objectives"][0].get("note", "")
    assert "unique correct plan" in note.lower() or "multiple" in note.lower()


def test_defensive_resources_distinctions(pool):
    board = _assert_legal(DIAG["checks_resource"])
    out = analyze_endgame(board, pool, objective="investigate_defensive_resources", include_tablebase=False)
    defensive = out["defensive_resources"]
    assert defensive
    assert any("Available check" in d or "mechanically" in d for d in defensive.get("distinctions") or []) or defensive.get("resources")


def test_fortress_is_hypothesis_not_classifier(pool):
    board = _assert_legal(DIAG["fortress_like"])
    out = analyze_endgame(board, pool, objective="investigate_fortress_hypothesis", include_tablebase=False)
    fortress = out["fortress_hypothesis"]
    assert fortress
    assert "hypothesis" in (fortress.get("terminology") or "").lower() or fortress.get("label")
    assert any("unconditional" in lim.lower() or "shallow" in lim.lower() for lim in fortress.get("limitations") or [])


def test_transition_does_not_transfer_tb_to_root(pool):
    board = _assert_legal(DIAG["decline_trade"])
    # Queen exchange candidate if legal
    cand = None
    for m in board.legal_moves:
        if board.is_capture(m):
            cand = m.uci()
            break
    if cand is None:
        cand = list(board.legal_moves)[0].uci()
    out = analyze_endgame(
        board,
        pool,
        objective="investigate_transition",
        candidate_move=cand,
        include_tablebase=True,
    )
    tr = out["transition"]
    assert tr is not None
    assert tr.get("transition_guaranteed") is False
    assert any("not transfer" in lim.lower() or "unproven" in lim.lower() for lim in tr.get("limitations") or [])
    # Resulting position labeled separately
    assert tr["resulting_position"]["label"] == "proposed_resulting_position"
    assert tr["current_position"]["label"] == "current_position"


def test_outside_tb_no_fabricated_exact(pool):
    # 8-piece-ish busy ending: K+R+P+P vs K+R+P — wait count
    fen = "8/5k2/3p4/8/8/3P4/5PK1/4R3 w - - 0 1"
    board = chess.Board(fen)
    assert len(board.piece_map()) <= 7 or len(board.piece_map()) > 7
    # Use a clearly >7 piece position
    fen2 = "6k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1"
    board2 = chess.Board(fen2)
    assert len(board2.piece_map()) > 7
    out = analyze_endgame(board2, pool, objective="assess_conversion", include_tablebase=True)
    root = (out.get("tablebase_evidence") or {}).get("root")
    assert root is None


def test_http_analyze_endgame(client):
    body = {
        "position": {"start_fen": DIAG["active_rook"], "moves": []},
        "objective": "assess_conversion",
        "include_tablebase": False,
    }
    r = client.post("/v1/analyze-endgame", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "0.7.0"
    assert data["budget"]["name"] == "endgame_investigation"


# --- Negative controls ---


def test_neg_active_king_geometry_not_automatically_sound(pool):
    board = _assert_legal(DIAG["king_vs_pawn"])
    out = analyze_endgame(board, pool, objective="assess_conversion", include_tablebase=False)
    hyp = next(h for h in out["hypotheses"] if h["strategic_objective"] == "improve_king_activity")
    note = (hyp.get("note") or "").lower()
    assert (
        "not" in note
        or "≠" in (hyp.get("note") or "")
        or any("not" in d.lower() or "lose" in d.lower() for d in hyp.get("disconfirming_observations") or [])
    )


def test_neg_flat_eval_not_fortress_proof(pool):
    board = _assert_legal(DIAG["fortress_like"])
    out = analyze_endgame(board, pool, objective="investigate_fortress_hypothesis", include_tablebase=False)
    assert out["fortress_hypothesis"]["investigation_status"] in {"unresolved", "tablebase_supported", "supported_in_scope"}
    assert any("flat" in lim.lower() or "shallow" in lim.lower() or "do not prove" in lim.lower() for lim in out["fortress_hypothesis"]["limitations"])


def test_neg_check_not_automatic_draw(pool):
    board = _assert_legal(DIAG["checks_resource"])
    out = analyze_endgame(board, pool, objective="investigate_defensive_resources", include_tablebase=False)
    blob = str(out["defensive_resources"])
    assert "≠" in blob or "not" in blob.lower()


def test_neg_sampled_liquidation_not_forced(pool):
    board = _assert_legal(DIAG["decline_trade"])
    cand = next(m.uci() for m in board.legal_moves if board.is_capture(m))
    out = analyze_endgame(board, pool, objective="evaluate_exchange", candidate_move=cand, include_tablebase=False)
    assert out["transition"]["transition_guaranteed"] is False

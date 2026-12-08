"""Phase 6A: piece-language material summaries and material_piece_delta claims."""
from __future__ import annotations

import chess

from chess_service.rules import claims, material
from chess_service.rules.board import build_board


def test_imbalance_summary_rook_up_not_pawn_metaphor():
    # White rook + 3 pawns vs Black nothing → up a rook and 3 pawns.
    board = build_board("4k3/8/8/8/8/8/PPP5/R3K3 w - - 0 1")
    assert material.balance(board) == 500 + 300
    assert material.pure_pawn_imbalance(board) is False
    summary = material.imbalance_summary(board)
    assert "rook" in summary
    assert "pawns up" not in summary


def test_imbalance_summary_rook_up_pawn_down_not_rook_and_pawn_up():
    """L003-style inventory: White R+P vs Black 2P → up a rook but a pawn down (net +400)."""
    board = build_board("R7/4k3/6p1/4p3/8/P7/4K3/8 b - - 0 37")
    assert material.balance(board) == 400
    assert material.count_deltas(board)[chess.ROOK] == 1
    assert material.count_deltas(board)[chess.PAWN] == -1
    summary = material.imbalance_summary(board)
    assert summary == "White is up a rook but a pawn down"
    assert "up a rook and a pawn" not in summary


def test_pure_pawn_imbalance_allows_pawn_language():
    board = build_board("4k3/8/8/8/8/8/P7/4K3 w - - 0 1")
    assert material.pure_pawn_imbalance(board) is True
    assert material.imbalance_summary(board) == "White is up a pawn"
    assert material.balance(board) == 100


def test_material_piece_delta_rook_lead():
    board = build_board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    ok = claims.material_piece_delta(board, chess.WHITE, chess.ROOK, 1)
    assert ok.holds
    bad = claims.material_piece_delta(board, chess.WHITE, chess.ROOK, 2)
    assert not bad.holds


def test_material_balance_reason_includes_summary():
    board = build_board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    check = claims.material_balance(board, 500)
    assert check.holds
    assert "up a rook" in check.reason
    assert "500 cp" in check.reason


def test_delta_between_capture_and_promotion():
    before = build_board("8/3P4/8/8/8/8/8/4K2k w - - 0 1")
    after = before.copy()
    after.push_san("d8=N")  # underpromotion
    delta = material.delta_between(before, after)
    assert delta["pawn"] == -1
    assert delta["knight"] == 1


def test_exchange_up_summary():
    # White rook vs Black knight → White up a rook and Black up a knight in counts,
    # but nominal balance favors White by 200.
    board = build_board("4k3/8/8/8/8/8/8/R3K1n1 w - - 0 1")
    # Black has a knight on g1
    assert material.balance(board) == 200
    summary = material.imbalance_summary(board)
    assert "rook" in summary
    assert material.pure_pawn_imbalance(board) is False


def test_wrong_position_material_claim_fails():
    start = build_board()
    # Claiming White is a pawn up at the start is false.
    assert not claims.material_balance(start, 100).holds
    assert claims.material_balance(start, 0).holds

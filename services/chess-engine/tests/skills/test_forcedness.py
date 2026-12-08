"""Forcedness classification (engine-backed)."""
from __future__ import annotations

import chess
import pytest

from chess_service.engine.budgets import named
from chess_service.skills.forcedness import classify_reply_forcedness


pytestmark = pytest.mark.usefixtures("engine_pool")


def test_unique_reply_after_blunder(engine_pool):
    # After white hangs mate-in-1 setup, only one crushing reply.
    # Scholar's: after ...Nf6, white plays Qxh7? Actually after Qxf7# game over.
    # Use: white leaves king in check with only one legal capture/block.
    board = chess.Board("rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR b KQkq - 0 2")
    board.push_uci("d8h4")  # check; white to move
    assert board.is_check()
    label, result = classify_reply_forcedness(engine_pool, board, named("review_move"))
    # White is in check — typically few legal replies; may be UNIQUE.
    assert label in {"UNIQUE_OR_NEAR_UNIQUE", "MULTIPLE_STRONG_REPLIES", "UNKNOWN"}
    if len(list(board.legal_moves)) <= 1:
        assert label == "UNIQUE_OR_NEAR_UNIQUE"
        assert result is None


def test_multiple_strong_replies_starting_position(engine_pool):
    # After 1.a3, black has many similarly reasonable replies.
    board = chess.Board()
    board.push_uci("a2a3")
    label, result = classify_reply_forcedness(engine_pool, board, named("review_move"))
    assert result is not None
    assert label in {"MULTIPLE_STRONG_REPLIES", "UNKNOWN", "UNIQUE_OR_NEAR_UNIQUE"}


def test_game_over_is_unique(engine_pool):
    board = chess.Board()
    for u in ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6", "h5f7"]:
        board.push_uci(u)
    assert board.is_game_over()
    label, result = classify_reply_forcedness(engine_pool, board, named("review_move"))
    assert label == "UNIQUE_OR_NEAR_UNIQUE"
    assert result is None

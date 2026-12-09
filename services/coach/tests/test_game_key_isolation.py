"""Phase 9A: conversational game_key must not collide on start FEN alone."""
from __future__ import annotations

from coach.working_context import game_key_for


def test_game_key_uses_workspace_revision():
    pos = {"start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "moves": []}
    a = game_key_for(pos, {"game_version": 1})
    b = game_key_for(pos, {"game_version": 2})
    assert a != b
    assert a.endswith("|gv1")
    assert b.endswith("|gv2")


def test_game_key_stable_across_ply_with_same_revision():
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    a = game_key_for({"start_fen": start, "moves": []}, {"game_version": 3})
    b = game_key_for({"start_fen": start, "moves": ["e2e4", "e7e5"]}, {"game_version": 3})
    assert a == b


def test_fallback_without_workspace_is_start_fen():
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert game_key_for({"start_fen": start, "moves": ["e2e4"]}) == start

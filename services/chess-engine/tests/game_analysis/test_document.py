"""Validated game document and identity tests."""
from __future__ import annotations

import chess
import pytest

from chess_service.game_analysis.document import InvalidGameDocument, build_game_document
from chess_service.game_analysis.identity import game_id_for, revision_id_for


def test_standard_start_empty_game():
    doc = build_game_document({"start_fen": chess.STARTING_FEN, "moves": []})
    assert doc.move_count() == 0
    assert doc.position_count() == 1
    assert doc.plies[0].fen_after == chess.STARTING_FEN


def test_custom_start_fen_and_moves():
    # K+P vs K endgame-ish custom start
    fen = "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"
    doc = build_game_document({"start_fen": fen, "moves": ["e2e3", "e5e4"]})
    assert doc.move_count() == 2
    assert doc.plies[1].move_uci == "e2e3"
    assert doc.plies[1].is_actual_game_move is True


def test_illegal_move_rejected():
    with pytest.raises(InvalidGameDocument):
        build_game_document({"moves": ["e2e5"]})


def test_invalid_pgn_rejected():
    with pytest.raises(InvalidGameDocument):
        build_game_document({"pgn": "1. e4 e5 2. Ke3 Ke6 3. Qxh8 *"})


def test_pgn_mainline_and_identity_isolation():
    pgn = """
[Event "A"]
[Result "1-0"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *
"""
    a = build_game_document({"pgn": pgn})
    b = build_game_document({"pgn": pgn.replace("[Event \"A\"]", "[Event \"B\"]")})
    # Same moves, different headers → distinct game ids
    assert a.game_id != b.game_id
    assert a.mainline_uci == b.mainline_uci
    assert a.move_count() == 6


def test_two_games_same_start_different_mainlines_isolated():
    a = build_game_document({"moves": ["e2e4", "e7e5"]})
    b = build_game_document({"moves": ["d2d4", "d7d5"]})
    assert a.game_id != b.game_id
    assert game_id_for(start_fen=chess.STARTING_FEN, mainline_uci=a.mainline_uci) == a.game_id


def test_revision_changes_when_mainline_extends():
    a = build_game_document({"moves": ["e2e4"]})
    b = build_game_document({"moves": ["e2e4", "e7e5"]})
    assert a.game_id != b.game_id or a.revision_id != b.revision_id
    assert revision_id_for(game_id=a.game_id, mainline_uci=a.mainline_uci) == a.revision_id

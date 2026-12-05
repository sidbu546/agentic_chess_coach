"""V1 anchor detection without requiring Stockfish."""
from __future__ import annotations

import chess

from chess_service.skills.anchor import find_anchor


def test_mate_score_anchor_against_mover():
    board = chess.Board()
    hit = find_anchor(
        board,
        [chess.Move.from_uci("e2e4")],
        best_score={"type": "cp", "value": 50, "pov": "white"},
        reviewed_score={"type": "mate", "value": -3, "pov": "white"},
    )
    assert hit is not None and hit.kind == "MATE"


def test_material_loss_in_pv():
    # White hangs a rook on a quiet square; black takes — no check at the leaf.
    board = chess.Board("4k3/8/8/8/8/8/1r6/R3K3 w - - 0 1")
    pv = [chess.Move.from_uci("a1a2"), chess.Move.from_uci("b2a2")]
    hit = find_anchor(
        board,
        pv,
        best_score={"type": "cp", "value": 0, "pov": "white"},
        reviewed_score={"type": "cp", "value": -500, "pov": "white"},
    )
    assert hit is not None and hit.kind == "MATERIAL_LOSS"
    assert hit.at_ply == 2


def test_forced_draw_while_winning():
    board = chess.Board("8/8/8/8/8/8/4q3/4K3 w - - 0 1")
    hit = find_anchor(
        board,
        [chess.Move.from_uci("e1e2")],
        best_score={"type": "cp", "value": 800, "pov": "white"},
        reviewed_score={"type": "cp", "value": 0, "pov": "white"},
    )
    assert hit is not None and hit.kind == "FORCED_DRAW"


def test_no_anchor_on_quiet_line():
    board = chess.Board()
    hit = find_anchor(
        board,
        [chess.Move.from_uci("g1f3"), chess.Move.from_uci("b8c6")],
        best_score={"type": "cp", "value": 30, "pov": "white"},
        reviewed_score={"type": "cp", "value": 20, "pov": "white"},
    )
    assert hit is None

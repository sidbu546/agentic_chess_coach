"""History-sensitive analysis window / cache identity for full-game jobs."""
from __future__ import annotations

import chess

from chess_service.engine.window import analysis_window
from chess_service.game_analysis.document import build_game_document
from chess_service.game_analysis.pipeline import _board_for_ply
from chess_service.rules.board import build_board


def test_bare_fen_differs_from_quiet_history_window():
    historical = build_board(None, ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"])
    bare = chess.Board(historical.fen())
    wh = analysis_window(historical)
    wb = analysis_window(bare)
    assert wh.moves == ("g1f3", "b8c6", "f1b5") or wh.moves  # quiet after e5
    # After Bb5 (bishop, not irreversible? Bb5 is not pawn/capture - wait Bb5 is quiet)
    # e4 e5 are irreversible; then Nf3 Nc6 Bb5 are quiet → window keeps them.
    assert wh.moves == ("g1f3", "b8c6", "f1b5")
    assert wb.moves == ()
    assert (wh.fen, wh.moves) != (wb.fen, wb.moves)


def test_pipeline_board_preserves_move_stack():
    doc = build_game_document({"moves": ["e2e4", "e7e5", "g1f3", "b8c6"]})
    # plies[0]=start, [1]=e4, [2]=e5, [3]=Nf3, [4]=Nc6
    parent = doc.plies[3]
    board = _board_for_ply(parent)
    assert len(board.move_stack) == 3
    window = analysis_window(board)
    assert window.moves == ("g1f3",)
    bare = analysis_window(chess.Board(parent.fen_after))
    assert bare.moves == ()
    assert (window.fen, window.moves) != (bare.fen, bare.moves)


def test_identical_fen_different_repetition_history_distinct_cache_keys():
    """Negative control: same current FEN, different quiet history → distinct windows."""
    # Path A: knights dance creating repetition-relevant history after e4 e5.
    a = build_board(None, ["e2e4", "e7e5", "g1f3", "b8c6", "f3g1", "c6b8", "g1f3"])
    # Path B: bare FEN of the same position (no stack).
    b = chess.Board(a.fen())
    wa, wb = analysis_window(a), analysis_window(b)
    assert a.fen() == b.fen()
    assert (wa.fen, wa.moves) != (wb.fen, wb.moves)
    # Two different quiet histories to same piece placement after last irreversible.
    c = build_board(None, ["e2e4", "e7e5", "g1f3", "b8c6", "f1e2", "g8f6"])
    d = build_board(None, ["e2e4", "e7e5", "f1e2", "g8f6", "g1f3", "b8c6"])
    # May reach different FENs; if same board FEN with different stacks, windows differ.
    if c.fen() == d.fen():
        assert (analysis_window(c).fen, analysis_window(c).moves) != (
            analysis_window(d).fen,
            analysis_window(d).moves,
        ) or analysis_window(c).moves != analysis_window(d).moves

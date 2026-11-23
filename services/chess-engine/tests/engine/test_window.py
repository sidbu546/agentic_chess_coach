"""Analysis window / cache-identity history cutting."""
from __future__ import annotations

import chess

from chess_service.engine.window import analysis_window, is_irreversible
from chess_service.rules.board import build_board


def test_start_position_has_empty_window_moves():
    board = chess.Board()
    window = analysis_window(board)
    assert window.fen == chess.STARTING_FEN
    assert window.moves == ()


def test_window_cuts_at_last_capture_or_pawn_move():
    board = build_board(None, ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"])
    window = analysis_window(board)
    # a7a6 is a pawn move, so the window starts after it with an empty move list.
    assert window.moves == ()
    assert window.fen == board.fen()
    assert board.fen().split()[0].startswith("r1bqkbnr/1ppp1ppp/p1n5/")


def test_quiet_moves_after_irreversible_are_kept():
    # After e4 e5, then Nf3 Nc6 are quiet; window keeps both knights' moves from the position after e5.
    board = build_board(None, ["e2e4", "e7e5", "g1f3", "b8c6"])
    window = analysis_window(board)
    assert window.moves == ("g1f3", "b8c6")
    rebuilt = window.board()
    assert rebuilt.fen() == board.fen()
    assert rebuilt.move_stack == board.move_stack[-2:]


def test_bare_fen_with_halfmove_clock_is_not_merged_with_history():
    fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 5 3"
    bare = analysis_window(chess.Board(fen))
    historical = analysis_window(build_board(None, ["e2e4", "e7e5"]))
    # Both reach the same board, but history length / stack differ for the engine.
    assert bare.fen.split()[0] == historical.fen.split()[0]
    assert bare.moves == ()
    # historical window starts after e5 (pawn), so moves empty too — same fen key after cut.
    assert historical.moves == ()
    # Distinct when quiet moves remain:
    with_quiet = analysis_window(build_board(None, ["e2e4", "e7e5", "g1f3"]))
    bare_after_nf3 = analysis_window(chess.Board(with_quiet.board().fen()))
    assert with_quiet.moves == ("g1f3",)
    assert bare_after_nf3.moves == ()
    assert (with_quiet.fen, with_quiet.moves) != (bare_after_nf3.fen, bare_after_nf3.moves)


def test_irreversible_detection():
    board = chess.Board()
    assert is_irreversible(board, chess.Move.from_uci("e2e4"))
    assert not is_irreversible(board, chess.Move.from_uci("g1f3"))
    board.push_uci("e2e4")
    board.push_uci("d7d5")
    assert is_irreversible(board, chess.Move.from_uci("e4d5"))

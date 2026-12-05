"""The rules layer used directly: boards, status, material, structure, moves, PGN trees and claims."""
from __future__ import annotations

import chess
import pytest

from chess_service.rules import claims, material, moves, structure
from chess_service.rules.board import (
    STARTING_FEN, IllegalHistoryMove, InvalidFen, build_board, history, is_legal, parse_uci,
)
from chess_service.rules.pgn import InvalidPgn, parse_pgn
from chess_service.rules.status import game_status
from tests.corpus import EDGE_FENS


def sq(name: str) -> chess.Square:
    return chess.parse_square(name)


# ---------------------------------------------------------------- board

def test_build_board_defaults_to_the_starting_position():
    assert build_board().fen() == STARTING_FEN
    assert build_board(None, ["e2e4", "e7e5"]).fullmove_number == 2


def test_build_board_keeps_the_move_stack_for_repetition():
    board = build_board(None, ["g1f3", "g8f6", "f3g1", "f6g8"] * 2)
    assert len(board.move_stack) == 8 and board.can_claim_threefold_repetition()
    assert history(board) == (STARTING_FEN, ["g1f3", "g8f6", "f3g1", "f6g8"] * 2)


def test_history_round_trips_from_a_custom_start():
    fen = EDGE_FENS["castling both sides"]
    board = build_board(fen, ["e1g1", "e8c8"])
    start, played = history(board)
    assert (start, played) == (fen, ["e1g1", "e8c8"])
    assert build_board(start, played).fen() == board.fen() == "2kr3r/8/8/8/8/8/8/R4RK1 w - - 2 2"


def test_build_board_rejects_bad_fens_and_bad_history():
    with pytest.raises(InvalidFen, match="Invalid start_fen"):
        build_board("not a fen")
    with pytest.raises(InvalidFen, match="not a legal chess position"):
        build_board("4k3/8/8/8/8/8/8/3KK3 w - - 0 1")
    with pytest.raises(IllegalHistoryMove) as raised:
        build_board(None, ["e2e4", "e2e4"])
    assert (raised.value.index, raised.value.move) == (1, "e2e4")
    for not_a_move in ("a1a1", "0000", "e2e4\n", "castle"):
        with pytest.raises(IllegalHistoryMove):
            build_board(None, [not_a_move])


def test_parse_uci_and_is_legal():
    board = build_board()
    assert parse_uci("e2e4") == chess.Move(chess.E2, chess.E4)
    assert parse_uci("e7e8q").promotion == chess.QUEEN
    assert parse_uci("e2e9") is None and parse_uci("") is None and parse_uci("a1a1") is None
    assert is_legal(board, parse_uci("e2e4")) and not is_legal(board, parse_uci("e2e5"))
    assert not is_legal(board, None) and not is_legal(board, chess.Move.null())


# ---------------------------------------------------------------- status, material, structure

def test_game_status_values():
    start = game_status(build_board())
    assert (start.state, start.is_game_over, start.in_check, start.winner, start.claimable_draws) == (
        "ongoing", False, False, None, ())
    mate = game_status(build_board(EDGE_FENS["checkmate"]))
    assert (mate.state, mate.is_game_over, mate.in_check, mate.winner) == ("checkmate", True, True, chess.BLACK)
    assert game_status(build_board(EDGE_FENS["stalemate"])).state == "stalemate"
    assert game_status(build_board(EDGE_FENS["fifty moves, clock 100"])).claimable_draws == ("fifty_moves",)


def test_material_counts_and_balance():
    board = build_board("4k3/8/8/8/8/8/PP6/RN2K3 w - - 0 1")
    assert material.counts(board, chess.WHITE) == {chess.PAWN: 2, chess.KNIGHT: 1, chess.BISHOP: 0,
                                                  chess.ROOK: 1, chess.QUEEN: 0}
    assert material.balance(board) == 2 * 100 + 300 + 500
    assert material.balance(build_board()) == 0
    assert material.balance(build_board("q3k3/8/8/8/8/8/8/R3K3 w - - 0 1")) == 500 - 900


def test_pawn_structure():
    board = build_board(EDGE_FENS["doubled and isolated pawns"])  # White: a2 d4 d5 g2 h2; Black: a7 b7 f7
    files = structure.file_pawns(board)
    assert [chess.FILE_NAMES[f.file] for f in files if f.is_open] == ["c", "e"]
    assert {chess.FILE_NAMES[f.file]: f.semi_open_for for f in files if f.semi_open_for is not None} == {
        "b": chess.WHITE, "d": chess.BLACK, "f": chess.WHITE, "g": chess.BLACK, "h": chess.BLACK}
    assert structure.pawns_on_file(board, chess.WHITE, 3) == 2 and structure.pawns_on_file(board, chess.BLACK, 3) == 0
    assert structure.is_isolated_pawn(board, sq("d4")) and structure.is_isolated_pawn(board, sq("a2"))
    assert not structure.is_isolated_pawn(board, sq("g2")) and not structure.is_isolated_pawn(board, sq("a7"))
    assert structure.passed_pawn_blockers(board, sq("d5")) == []  # nothing on c, d or e ahead of it
    assert [chess.square_name(s) for s in structure.passed_pawn_blockers(board, sq("a2"))] == ["a7", "b7"]
    assert [chess.square_name(s) for s in structure.passed_pawn_blockers(board, sq("f7"))] == ["g2"]
    assert structure.is_pawn(board, sq("d4")) and not structure.is_pawn(board, sq("e1")) and not structure.is_pawn(board, sq("e4"))


def test_bishop_pair_needs_both_square_colours():
    assert structure.has_bishop_pair(build_board(), chess.WHITE)
    assert not structure.has_bishop_pair(build_board("4k3/8/8/8/8/8/8/B1B1K3 w - - 0 1"), chess.WHITE)  # both dark
    assert structure.has_bishop_pair(build_board("4k3/8/8/8/8/8/8/BB2K3 w - - 0 1"), chess.WHITE)
    assert not structure.has_bishop_pair(build_board("4k3/8/8/8/8/8/8/BB2K3 w - - 0 1"), chess.BLACK)


# ---------------------------------------------------------------- moves

def test_check_move_reports_one_problem_or_none():
    board = build_board()
    assert moves.check_move(board, "e2e4") == moves.MoveCheck(chess.Move(chess.E2, chess.E4), None)
    assert moves.check_move(board, "e2e4").legal
    assert moves.check_move(board, "e2e5").problem == moves.ILLEGAL_MOVE
    assert moves.check_move(board, "nonsense").problem == moves.UNPARSEABLE_MOVE
    assert moves.check_move(board, "Nf3", "san").move == chess.Move(chess.G1, chess.F3)
    assert moves.check_move(board, "Nf6", "san") == moves.MoveCheck(None, moves.ILLEGAL_MOVE)
    assert moves.check_move(build_board(EDGE_FENS["stalemate"]), "h8h7").problem == moves.GAME_OVER
    assert board.fen() == STARTING_FEN and not board.move_stack  # checking never changes the board


def test_castling_is_always_spelled_as_the_king_move():
    board = build_board(EDGE_FENS["castling both sides"])
    for sent, spelled in [("e1g1", "e1g1"), ("e1h1", "e1g1"), ("e1c1", "e1c1"), ("e1a1", "e1c1")]:
        check = moves.check_move(board, sent)
        assert check.legal and check.move.uci() == spelled
    assert moves.check_move(board, "O-O", "san").move.uci() == "e1g1"
    assert moves.canonical(board, chess.Move.from_uci("a1b1")) == chess.Move.from_uci("a1b1")


def test_sorted_legal_moves_and_san():
    board = build_board()
    listed = moves.sorted_legal_moves(board)
    assert [m.uci() for m in listed] == sorted(m.uci() for m in board.legal_moves) and len(listed) == 20
    assert [m.uci() for m in moves.sorted_legal_moves(board, chess.G1)] == ["g1f3", "g1h3"]
    assert moves.san(board, chess.Move.from_uci("g1f3")) == "Nf3"


def test_absolute_pins_on_a_square():
    board = build_board(EDGE_FENS["absolute pin, knight"])
    assert [chess.square_name(p.slider.square) for p in moves.absolute_pins_on(board, sq("c3"))] == ["b4"]
    assert moves.absolute_pins_on(board, sq("f3")) == []


# ---------------------------------------------------------------- PGN

def test_parse_pgn_builds_a_tree_in_depth_first_order():
    parsed = parse_pgn("1. e4 e5 (1... c5 2. Nf3) 2. Nf3 *")
    assert [(n.id, n.parent_id, n.san, n.is_mainline, n.children) for n in parsed.nodes] == [
        ("n1", None, "e4", True, ["n2", "n4"]),
        ("n2", "n1", "e5", True, ["n3"]),
        ("n3", "n2", "Nf3", True, []),
        ("n4", "n1", "c5", False, ["n5"]),
        ("n5", "n4", "Nf3", False, []),
    ]
    assert parsed.mainline == ["n1", "n2", "n3"] and parsed.result == "*" and parsed.start_fen == STARTING_FEN
    assert parsed.nodes[4].history == ("e2e4", "c7c5", "g1f3") and parsed.nodes[4].ply == 3
    assert parsed.nodes[4].fen_after == build_board(None, ["e2e4", "c7c5", "g1f3"]).fen()


def test_parse_pgn_reads_comments_nags_and_headers():
    parsed = parse_pgn('[White "A"]\n[Result "0-1"]\n\n1. f3 $2 {weakens the king} e5 2. g4?? Qh4# 0-1')
    assert parsed.headers["White"] == "A" and parsed.result == "0-1"
    f3, e5, g4, qh4 = parsed.nodes
    assert (f3.nags, f3.comment) == ((2,), "weakens the king")
    assert (e5.nags, e5.comment) == ((), None)
    assert g4.nags == (4,) and qh4.san == "Qh4#"


def test_parse_pgn_errors():
    with pytest.raises(InvalidPgn, match="No game found"):
        parse_pgn("")
    with pytest.raises(InvalidPgn, match="illegal san"):
        parse_pgn("1. e4 e5 2. Ke3 *")
    with pytest.raises(InvalidPgn, match="ambiguous san"):
        parse_pgn('[FEN "4k3/8/8/8/8/2N5/8/4K1N1 w - - 0 1"]\n\n1. Ne2 *')


# ---------------------------------------------------------------- claims

def test_move_claims():
    board = build_board(EDGE_FENS["absolute pin, knight"])
    assert claims.legal_move(board, "e2e4") == claims.ClaimCheck(True, "e2e4 is legal")
    pinned = claims.legal_move(board, "c3e4")
    assert (pinned.holds, pinned.reason) == (False, "c3e4 is not legal")
    assert [chess.square_name(p.slider.square) for p in pinned.evidence] == ["b4"]  # the pin is the evidence
    assert claims.legal_move(board, "e2e5").evidence == ()  # illegal for another reason
    assert claims.legal_move(board, "a1a1") == claims.ClaimCheck(False, "a1a1 is not legal")
    assert claims.legal_line(board, ["e2e3", "e8g8", "g1f3"]) == claims.ClaimCheck(True, "all 3 moves are legal")
    assert claims.legal_line(board, ["e2e3", "e8c8"]) == claims.ClaimCheck(False, "move 2 (e8c8) is illegal")
    assert board.move_stack == []  # walking a line does not change the board


def test_piece_and_attack_claims_are_geometric():
    board = build_board(EDGE_FENS["absolute pin, knight"])
    assert claims.piece_on(board, sq("c3"), chess.KNIGHT, chess.WHITE) == claims.ClaimCheck(True, "c3 holds: white knight")
    assert claims.piece_on(board, sq("c3"), chess.KNIGHT, chess.BLACK).holds is False
    assert claims.piece_on(board, sq("e4"), chess.PAWN, chess.WHITE) == claims.ClaimCheck(False, "e4 holds: empty")
    # the pinned knight still attacks e4 and defends e2, although it cannot move
    assert claims.attacks(board, sq("c3"), sq("e4")) == claims.ClaimCheck(True, "c3 attacks e4")
    assert claims.defends(board, sq("c3"), sq("e2")) == claims.ClaimCheck(True, "c3 defends e2")
    assert claims.defends(board, sq("c3"), sq("e4")) == claims.ClaimCheck(False, "c3 does not defend e4")  # empty
    assert claims.defends(board, sq("b4"), sq("c3")).holds is False  # an enemy piece is attacked, not defended
    assert claims.attacks(board, sq("b4"), sq("c3")).holds is True
    assert claims.attacks(board, sq("e4"), sq("e5")) == claims.ClaimCheck(False, "no piece on e4")
    assert claims.attacks(board, sq("a1"), sq("a2")).holds is True  # attacking a square holding one's own pawn


def test_hanging_and_check_claims():
    board = build_board(EDGE_FENS["defender is pinned"])
    found = claims.hanging(board, sq("d4"))
    assert (found.holds, found.reason) == (True, "d4 is hanging")
    assert [chess.square_name(a.square) for a in found.evidence[0].attackers] == ["c5"]
    assert claims.hanging(board, sq("c5")) == claims.ClaimCheck(False, "c5 is not hanging")
    in_check = build_board(EDGE_FENS["castling while in check"])
    assert claims.in_check(in_check, chess.WHITE) == claims.ClaimCheck(True, "white is in check")
    assert claims.in_check(in_check, chess.BLACK) == claims.ClaimCheck(False, "black is not in check")


def test_structure_claims():
    board = build_board(EDGE_FENS["doubled and isolated pawns"])
    check = claims.material_balance(board, 200)
    assert check.holds and "200 cp" in check.reason and "2 pawns" in check.reason
    assert claims.material_balance(board, 0).holds is False
    assert claims.open_file(board, 2, None) == claims.ClaimCheck(True, "c-file is open (no pawns on it)")
    assert claims.open_file(board, 3, None) == claims.ClaimCheck(False, "d-file is not open (white pawns on it)")
    assert claims.open_file(board, 3, chess.BLACK) == claims.ClaimCheck(True, "d-file is semi-open for black (white pawns on it)")
    assert claims.open_file(board, 3, chess.WHITE).holds is False
    assert claims.open_file(board, 0, chess.WHITE) == claims.ClaimCheck(
        False, "a-file is not semi-open for white (white, black pawns on it)")
    assert claims.open_file(board, 2, chess.WHITE).holds is False  # fully open is not "semi-open for"
    assert claims.doubled_pawns(board, chess.WHITE, 3) == claims.ClaimCheck(True, "white has 2 pawn(s) on the d-file")
    assert claims.doubled_pawns(board, chess.BLACK, 3) == claims.ClaimCheck(False, "black has 0 pawn(s) on the d-file")
    assert claims.isolated_pawn(board, sq("d4")) == claims.ClaimCheck(True, "d4 is isolated")
    assert claims.isolated_pawn(board, sq("g2")) == claims.ClaimCheck(False, "g2 is not isolated")
    assert claims.isolated_pawn(board, sq("e1")) == claims.ClaimCheck(False, "no pawn on e1")
    assert claims.passed_pawn(board, sq("d5")) == claims.ClaimCheck(True, "d5 is passed")
    assert claims.passed_pawn(board, sq("a2")) == claims.ClaimCheck(False, "a2 is not passed (stopped by a7, b7)")
    assert claims.passed_pawn(board, sq("c3")) == claims.ClaimCheck(False, "no pawn on c3")
    assert claims.bishop_pair(build_board(), chess.WHITE) == claims.ClaimCheck(True, "white has the bishop pair (2 bishop(s))")
    assert claims.bishop_pair(board, chess.BLACK) == claims.ClaimCheck(False, "black has not got the bishop pair (0 bishop(s))")

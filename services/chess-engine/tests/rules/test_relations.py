"""The rules layer's relations: geometric attacks, alignments, and what stays separate from legality."""
from __future__ import annotations

import chess

from chess_service.rules import relations
from chess_service.rules.board import build_board, is_legal
from chess_service.rules.moves import sorted_legal_moves
from tests import corpus
from tests.corpus import EDGE_FENS


def sq(name: str) -> chess.Square:
    return chess.parse_square(name)


def names(squares) -> list[str]:
    return [chess.square_name(square) for square in squares]


def alignment(board: chess.Board, slider: str, front: str) -> relations.Alignment:
    return next(a for a in relations.alignments(board)
                if a.slider.square == sq(slider) and a.front.square == sq(front))


# ---------------------------------------------------------------- attacks are not legal moves

def test_an_absolutely_pinned_piece_still_attacks_but_cannot_move():
    board = build_board(EDGE_FENS["absolute pin, knight"])  # Nc3 is pinned to the king by Bb4
    assert names(relations.attacked_squares(board, sq("c3"))) == ["b1", "d1", "a2", "e2", "a4", "e4", "b5", "d5"]
    assert sorted_legal_moves(board, sq("c3")) == []


def test_attacks_do_not_depend_on_whose_turn_it_is():
    white_to_move = build_board(EDGE_FENS["middlegame"].replace(" b ", " w "))
    black_to_move = build_board(EDGE_FENS["middlegame"])
    for square in chess.SquareSet(white_to_move.occupied):
        assert relations.attacked_squares(white_to_move, square) == relations.attacked_squares(black_to_move, square)
    # legal moves do: the side not to move has none
    assert sorted_legal_moves(black_to_move, sq("d3")) == []
    assert len(sorted_legal_moves(white_to_move, sq("d3"))) > 0


def test_a_pinned_piece_still_gives_check_and_guards_squares():
    board = build_board(EDGE_FENS["check by a pinned knight"])  # Nc3 is pinned by Bb4 yet checks the king on e4
    assert relations.absolute_pins(board)[0].front.square == sq("c3")
    assert names(relations.checkers(board)) == ["c3"]
    moves = [move.uci() for move in sorted_legal_moves(board)]
    assert "e4d5" not in moves  # d5 is guarded by the pinned knight
    assert moves == ["b4c3", "e4d3", "e4d4", "e4e3", "e4e5", "e4f3", "e4f4", "e4f5"]


def test_attackers_are_geometric_and_unpinned_attackers_respect_absolute_pins():
    board = build_board(EDGE_FENS["defender is pinned"])  # Be3 is pinned on the e-file and "defends" Nd4
    assert names(relations.attackers(board, chess.WHITE, sq("d4"))) == ["e3"]
    assert relations.unpinned_attackers(board, chess.WHITE, sq("d4")) == []
    assert names(relations.unpinned_attackers(board, chess.BLACK, sq("d4"))) == ["c5"]


def test_a_pinned_piece_counts_as_an_attacker_along_its_pin_line():
    board = build_board(EDGE_FENS["absolute pin, rook may move along the file"])  # Re2 pinned by Re8
    assert names(relations.unpinned_attackers(board, chess.WHITE, sq("e8"))) == ["e2"]
    assert names(relations.attackers(board, chess.WHITE, sq("a2"))) == ["e2"]
    assert relations.unpinned_attackers(board, chess.WHITE, sq("a2")) == []
    assert [m.uci() for m in sorted_legal_moves(board, sq("e2"))] == ["e2e3", "e2e4", "e2e5", "e2e6", "e2e7", "e2e8"]


# ---------------------------------------------------------------- alignments

def test_alignments_are_pure_geometry():
    board = build_board(EDGE_FENS["relative pin, bishop shields rook"])  # Qd8, Bd4, Rd1 on the d-file
    found = relations.alignments(board)
    assert [(names([a.slider.square, a.front.square, a.behind.square])) for a in found] == [
        ["d8", "d4", "d1"], ["d1", "d4", "d8"]]
    through_bishop = alignment(board, "d8", "d4")
    assert names(through_bishop.squares) == ["d8", "d7", "d6", "d5", "d4", "d3", "d2", "d1"]
    assert through_bishop.shields_own_piece and not through_bishop.is_absolute_pin
    assert not through_bishop.masks_enemy_piece
    behind_bishop = alignment(board, "d1", "d4")
    assert behind_bishop.masks_enemy_piece and not behind_bishop.shields_own_piece


def test_a_shielding_piece_that_is_not_absolutely_pinned_is_free_to_move():
    """The alignment says where pieces stand. It makes no claim about moving the piece in front."""
    board = build_board(EDGE_FENS["relative pin, bishop shields rook"])
    assert alignment(board, "d8", "d4").shields_own_piece
    assert len(sorted_legal_moves(board, sq("d4"))) == 13  # every bishop move is legal
    assert relations.absolute_pins(board) == []


def test_a_shielding_piece_may_be_able_to_capture_the_slider():
    board = build_board(EDGE_FENS["relative pin, pinned piece can take the pinner"])  # Bg4, Bf3, Qd1
    shield = alignment(board, "g4", "f3")
    assert names(shield.squares) == ["g4", "f3", "e2", "d1"]
    assert shield.shields_own_piece and not shield.is_absolute_pin
    assert is_legal(board, chess.Move.from_uci("f3g4"))


def test_only_a_shielded_king_makes_an_absolute_pin():
    board = build_board(EDGE_FENS["absolute pin, knight"])
    pin = alignment(board, "b4", "c3")
    assert pin.is_absolute_pin and pin.behind.piece_type == chess.KING
    assert names(pin.squares) == ["b4", "c3", "d2", "e1"]
    assert relations.absolute_pins(board) == [pin]


def test_a_king_in_front_is_a_check_not_a_shield():
    board = build_board("4r1k1/8/8/8/8/8/4K3/4R3 w - - 0 1")  # Re8 checks Ke2; Re1 stands behind the king
    behind_king = alignment(board, "e8", "e2")
    assert behind_king.front.piece_type == chess.KING
    assert not behind_king.shields_own_piece and not behind_king.is_absolute_pin


def test_alignment_kinds_cover_every_colour_combination():
    board = build_board(EDGE_FENS["pinned from two directions"])  # Rd8 and Ba7 both look through Nd4
    file_line, diagonal = alignment(board, "d8", "d4"), alignment(board, "a7", "d4")
    assert file_line.shields_own_piece and not file_line.is_absolute_pin  # the queen is behind
    assert diagonal.is_absolute_pin  # the king is behind
    own_own = alignment(build_board(chess.STARTING_FEN), "a1", "b1")  # rook, knight, bishop: all White
    assert not own_own.shields_own_piece and not own_own.masks_enemy_piece


def test_alignment_invariants_on_random_positions():
    checked = 0
    for ref in list(corpus.edge_refs()) + list(corpus.position_refs(seed=11, games=20)):
        board = corpus.board_of(ref)
        for a in relations.alignments(board):
            assert a.squares[0] == a.slider.square and a.squares[-1] == a.behind.square
            assert a.slider.piece_type in (chess.ROOK, chess.BISHOP, chess.QUEEN)
            occupied = [s for s in a.squares[1:] if board.piece_at(s) is not None]
            assert occupied == [a.front.square, a.behind.square]
            assert chess.SquareSet(chess.ray(a.slider.square, a.behind.square)).issuperset(a.squares)
            assert a.behind.square not in board.attacks(a.slider.square)  # the front piece blocks the line
            assert a.front.square in board.attacks(a.slider.square)
            checked += 1
    assert checked > 1000


def test_absolute_pins_agree_with_python_chess_on_random_positions():
    """An independent check: python-chess computes pins its own way (pin masks from the king)."""
    pinned_seen = 0
    for ref in list(corpus.edge_refs()) + list(corpus.position_refs(seed=12, games=40)):
        board = corpus.board_of(ref)
        mine = {a.front.square for a in relations.absolute_pins(board)}
        library = {square for square, piece in board.piece_map().items()
                   if piece.piece_type != chess.KING and board.is_pinned(piece.color, square)}
        assert mine == library, board.fen()
        pinned_seen += len(mine)
    assert pinned_seen > 15


# ---------------------------------------------------------------- hanging

def test_hanging_ignores_a_defender_that_is_pinned_away():
    board = build_board(EDGE_FENS["defender is pinned"])
    found = relations.hanging_pieces(board)
    assert [(chess.square_name(h.piece.square), names(a.square for a in h.attackers)) for h in found] == [
        ("d4", ["c5"]), ("e3", ["e8"])]


def test_hanging_needs_an_attacker_and_no_defender_and_is_never_a_king():
    assert relations.hanging_pieces(build_board(chess.STARTING_FEN)) == []
    board = build_board("4k3/8/8/8/3r4/8/8/3RK3 w - - 0 1")  # rooks face each other; only White's is defended
    assert names(h.piece.square for h in relations.hanging_pieces(board)) == ["d4"]
    in_check = build_board(EDGE_FENS["castling while in check"])
    assert all(h.piece.piece_type != chess.KING for h in relations.hanging_pieces(in_check))


def test_occupied_squares_follow_the_library_order_the_reference_relies_on():
    for fen in EDGE_FENS.values():
        board = build_board(fen)
        assert relations.occupied_squares(board) == list(board.piece_map())

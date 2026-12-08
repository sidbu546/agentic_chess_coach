"""Explicit chess edge cases, checked at the contract level with hand-derived expectations.

These do not consult the reference implementation: every expected value below was
worked out from the rules of chess, so they would catch a mistake that the service
and the reference shared.
"""
from __future__ import annotations

import chess
import pytest

from chess_service.errors import ContractError
from chess_service.handlers.game import game
from chess_service.handlers.move import play
from chess_service.handlers.position import describe
from tests.corpus import EDGE_FENS
from tests.support import schema_errors

START = chess.STARTING_FEN


def ref(fen: str | None = None, *moves: str) -> dict:
    position = {"moves": list(moves)}
    if fen is not None:
        position["start_fen"] = fen
    return position


def position(fen: str | None = None, *moves: str, **include) -> dict:
    request = {"position": ref(fen, *moves)}
    if include:
        request["include"] = include
    response = describe(request)
    assert not schema_errors("PositionResponse", response)
    return response


def move(fen: str | None, text: str, *moves: str, notation: str | None = None) -> dict:
    request = {"position": ref(fen, *moves), "move": text}
    if notation:
        request["notation"] = notation
    response = play(request)
    assert not schema_errors("MoveResponse", response)
    return response


def ucis(response: dict) -> list[str]:
    return [m["uci"] for m in response["legal_moves"]]


def sans(response: dict) -> dict[str, str]:
    return {m["uci"]: m["san"] for m in response["legal_moves"]}


def facts(response: dict, kind: str) -> list[dict]:
    return [f for f in response["facts"] if f["kind"] == kind]


def piece_view(response: dict, square: str) -> dict:
    return next(p for p in response["pieces"] if p["piece"]["square"] == square)


def test_every_edge_position_is_a_legal_position():
    for name, fen in EDGE_FENS.items():
        board = chess.Board(fen)
        assert board.is_valid(), name
        assert position(fen)["position"]["fen"] == board.fen(), name


# ---------------------------------------------------------------- basics

def test_starting_position():
    r = position()
    assert r["position"] == {"fen": START, "side_to_move": "white", "fullmove_number": 1,
                             "halfmove_clock": 0, "ply": 0}
    assert r["status"] == {"state": "ongoing", "is_game_over": False, "in_check": False, "winner": None,
                           "claimable_draws": []}
    assert len(r["legal_moves"]) == 20
    assert ucis(r) == sorted(ucis(r))
    assert sans(r)["e2e4"] == "e4" and sans(r)["g1f3"] == "Nf3" and sans(r)["b1a3"] == "Na3"
    assert set(ucis(r)) == ({f"{f}2{f}3" for f in "abcdefgh"} | {f"{f}2{f}4" for f in "abcdefgh"}
                            | {"b1a3", "b1c3", "g1f3", "g1h3"})
    full = {"pawn": 8, "knight": 2, "bishop": 2, "rook": 2, "queen": 1}
    assert r["material"] == {"white": full, "black": full, "balance_cp": 0}
    assert r["facts"] == []
    assert "pieces" not in r


def test_include_switches():
    r = position(None, legal_moves=False, facts=False, pieces=True)
    assert r["legal_moves"] == [] and r["facts"] == []
    assert len(r["pieces"]) == 32
    assert [p["piece"]["square"] for p in r["pieces"]][:3] == ["a1", "b1", "c1"]


def test_normal_legal_move():
    r = move(None, "e2e4")
    assert r["legal"] is True and r["reason"] is None
    assert r["move"] == {"uci": "e2e4", "san": "e4"}
    assert r["next"] == {"start_fen": START, "moves": ["e2e4"]}
    # no black pawn can capture en passant, so the FEN carries no en passant square
    assert r["position"] == {"fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
                             "side_to_move": "black", "fullmove_number": 1, "halfmove_clock": 0, "ply": 1}
    assert r["status"]["state"] == "ongoing"


def test_move_in_san_and_uci_agree():
    assert move(None, "Nf3", notation="san") == move(None, "g1f3")
    assert move(None, "g1f3", notation="uci") == move(None, "g1f3")


def test_illegal_move_is_a_normal_response():
    r = move(None, "e2e5")
    assert r == {"schema_version": "0.4.0", "legal": False, "move": None, "next": None, "position": None,
                 "status": None, "reason": {"code": "illegal_move", "message": "e2e5 is not legal in this position."}}
    assert move(None, "e7e5")["reason"]["code"] == "illegal_move"  # not White's piece
    assert move(None, "e3e4")["reason"]["code"] == "illegal_move"  # empty square


@pytest.mark.parametrize("text, notation, code", [
    ("e2e9", "uci", "unparseable_move"), ("", "uci", "unparseable_move"), ("Nf3", "uci", "unparseable_move"),
    ("a1a1", "uci", "unparseable_move"), ("e2e4q", "uci", "illegal_move"), ("0000", "uci", "illegal_move"),
    ("Zz9", "san", "unparseable_move"), ("e2 e4", "san", "unparseable_move"), ("", "san", "unparseable_move"),
    ("Nf6", "san", "illegal_move"), ("O-O", "san", "illegal_move"), ("Qxd8+", "san", "illegal_move"),
    ("--", "san", "illegal_move"),
])
def test_unreadable_and_illegal_text(text, notation, code):
    r = move(None, text, notation=notation)
    assert r["legal"] is False and r["reason"]["code"] == code
    assert "facts" not in r["reason"]


# ---------------------------------------------------------------- en passant

EP_MOVES = ["e2e4", "a7a6", "e4e5", "d7d5"]


def test_en_passant_capture():
    before = position(None, *EP_MOVES)
    assert before["position"]["fen"] == EDGE_FENS["en passant available"]
    assert sans(before)["e5d6"] == "exd6"
    r = move(None, "e5d6", *EP_MOVES)
    assert r["legal"] is True and r["move"] == {"uci": "e5d6", "san": "exd6"}
    after = chess.Board(r["position"]["fen"])
    assert after.piece_at(chess.D5) is None  # the captured pawn is gone from d5
    assert after.piece_at(chess.D6) == chess.Piece(chess.PAWN, chess.WHITE)
    assert position(None, *EP_MOVES, "e5d6")["material"]["balance_cp"] == 100


def test_en_passant_is_only_available_immediately():
    late = [*EP_MOVES, "h2h3", "h7h6"]
    assert "e5d6" not in ucis(position(None, *late))
    assert move(None, "e5d6", *late)["reason"]["code"] == "illegal_move"


def test_en_passant_that_would_expose_the_king_is_illegal():
    fen = EDGE_FENS["en passant exposes the king"]  # Ka5 Pb5 against pawn c5 and Rh5, c6 is the e.p. square
    r = position(fen)
    assert "b5c6" not in ucis(r)
    assert ucis(r) == ["a5a4", "a5a6", "a5b6", "b5b6"]
    # taking would remove both pawns from the fifth rank and leave the king facing the rook.
    # No pin fact explains it: two pieces stand between rook and king.
    refused = move(fen, "b5c6")
    assert refused["reason"] == {"code": "illegal_move", "message": "b5c6 is not legal in this position."}
    assert facts(r, "pin") == []
    assert r["position"]["fen"] == "8/8/8/KPp4r/8/8/8/7k w - - 0 1"  # no legal capture, so no e.p. square


def test_en_passant_can_answer_a_check():
    fen = EDGE_FENS["en passant answers a check"]  # the d4 pawn has just advanced two squares, giving check
    r = position(fen)
    assert r["status"]["in_check"] is True
    assert facts(r, "check") == [{"kind": "check", "checker": {"square": "d4", "type": "pawn", "color": "white"},
                                  "king": {"square": "c5", "type": "king", "color": "black"}}]
    assert sans(r)["e4d3"] == "exd3"
    assert move(fen, "e4d3")["legal"] is True


# ---------------------------------------------------------------- castling

def castling_moves(fen: str, *moves: str) -> list[str]:
    return [u for u in ucis(position(fen, *moves)) if u in ("e1g1", "e1c1", "e8g8", "e8c8")]


def test_castling_both_sides():
    fen = EDGE_FENS["castling both sides"]
    r = position(fen)
    assert castling_moves(fen) == ["e1c1", "e1g1"]
    assert sans(r)["e1g1"] == "O-O" and sans(r)["e1c1"] == "O-O-O"
    after = move(fen, "e1g1")
    assert after["position"]["fen"] == "r3k2r/8/8/8/8/8/8/R4RK1 b kq - 1 1"
    assert move(fen, "O-O-O", notation="san")["position"]["fen"] == "r3k2r/8/8/8/8/8/8/2KR3R b kq - 1 1"
    assert move(fen, "0-0", notation="san")["move"] == {"uci": "e1g1", "san": "O-O"}


def test_castling_rights_are_lost_by_moving_king_or_rook():
    fen = EDGE_FENS["castling both sides"]
    king_moved = position(fen, "e1e2", "e8e7", "e2e1", "e7e8")
    assert king_moved["position"]["fen"] == "r3k2r/8/8/8/8/8/8/R3K2R w - - 4 3"
    assert castling_moves(fen, "e1e2", "e8e7", "e2e1", "e7e8") == []
    rook_moved = position(fen, "h1h2", "a8a7", "h2h1", "a7a8")
    assert rook_moved["position"]["fen"] == "r3k2r/8/8/8/8/8/8/R3K2R w Qk - 4 3"
    assert castling_moves(fen, "h1h2", "a8a7", "h2h1", "a7a8") == ["e1c1"]
    assert castling_moves(fen, "h1h2", "a8a7", "h2h1", "a7a8", "a1b1") == ["e8g8"]


def test_castling_right_is_lost_when_the_rook_is_captured():
    fen = "r3k2r/8/8/8/8/8/6b1/R3K2R b KQkq - 0 1"
    r = move(fen, "g2h1")
    assert r["move"]["san"] == "Bxh1"
    assert r["position"]["fen"] == "r3k2r/8/8/8/8/8/8/R3K2b w Qkq - 0 2"
    assert castling_moves(fen, "g2h1") == ["e1c1"]


def test_castling_through_check_is_illegal():
    fen = EDGE_FENS["castling through check"]  # a black rook on f8 covers f1
    assert castling_moves(fen) == ["e1c1"]
    assert move(fen, "e1g1")["reason"]["code"] == "illegal_move"
    assert move(fen, "O-O", notation="san")["reason"]["code"] == "illegal_move"


def test_castling_into_check_is_illegal():
    assert castling_moves(EDGE_FENS["castling into check"]) == ["e1c1"]  # g1 is covered


def test_castling_while_in_check_is_illegal():
    fen = EDGE_FENS["castling while in check"]
    r = position(fen)
    assert r["status"]["in_check"] is True
    assert castling_moves(fen) == []
    refused = move(fen, "e1g1")
    assert refused["reason"]["code"] == "illegal_move"
    assert refused["reason"]["facts"] == [{"kind": "check", "checker": {"square": "e2", "type": "rook", "color": "black"},
                                           "king": {"square": "e1", "type": "king", "color": "white"}}]
    # castling rights survive the check; only the move is unavailable now
    assert r["position"]["fen"].split()[2] == "KQ"


def test_castling_is_legal_when_only_the_rook_passes_an_attacked_square():
    assert castling_moves(EDGE_FENS["castling with b1 attacked"]) == ["e1c1", "e1g1"]
    assert castling_moves("4k2r/8/8/8/8/8/8/R3K2R w KQ - 0 1") == ["e1c1", "e1g1"]  # h1 itself is attacked


# ---------------------------------------------------------------- promotion

def test_promotion_offers_four_pieces():
    fen = EDGE_FENS["promotion"]
    r = position(fen)
    assert [u for u in ucis(r) if u.startswith("a7")] == ["a7a8b", "a7a8n", "a7a8q", "a7a8r"]
    # queen and rook check the king on a1 down the file; bishop and knight do not
    assert {u: s for u, s in sans(r).items() if u.startswith("a7")} == {
        "a7a8q": "a8=Q+", "a7a8r": "a8=R+", "a7a8b": "a8=B", "a7a8n": "a8=N"}
    assert move(fen, "a7a8")["reason"]["code"] == "illegal_move"  # the piece must be named
    assert move(fen, "a8=Q", notation="san")["move"] == {"uci": "a7a8q", "san": "a8=Q+"}


def test_underpromotion():
    fen = EDGE_FENS["promotion"]
    r = move(fen, "a7a8n")
    assert r["move"] == {"uci": "a7a8n", "san": "a8=N"}
    assert r["position"]["fen"] == "N7/8/8/8/8/8/8/k6K b - - 0 1"
    assert position(fen, "a7a8n")["material"]["white"] == {"pawn": 0, "knight": 1, "bishop": 0, "rook": 0, "queen": 0}
    rook = move(fen, "a8=R", notation="san")
    assert rook["move"] == {"uci": "a7a8r", "san": "a8=R+"} and rook["status"]["in_check"] is True


def test_promotion_by_capture_and_for_black():
    assert sans(position(EDGE_FENS["promotion by capture"]))["a7b8q"] == "axb8=Q"
    assert sans(position(EDGE_FENS["black promotion"]))["a2a1q"] == "a1=Q+"
    assert move(EDGE_FENS["black promotion"], "a2a1q")["position"]["fen"] == "K6k/8/8/8/8/8/8/q7 w - - 0 2"


# ---------------------------------------------------------------- check, mate, draws

def test_double_check_leaves_only_king_moves():
    r = position(EDGE_FENS["double check"])  # knight f6 and rook e1 both check the king on e8
    assert r["status"]["in_check"] is True and r["status"]["state"] == "ongoing"
    assert [f["checker"]["square"] for f in facts(r, "check")] == ["e1", "f6"]
    assert ucis(r) == ["e8d8", "e8f7", "e8f8"]


def test_checkmate():
    mate = ["f2f3", "e7e5", "g2g4", "d8h4"]
    last = move(None, "d8h4", *mate[:-1])
    assert last["move"] == {"uci": "d8h4", "san": "Qh4#"}
    r = position(None, *mate)
    assert r["position"]["fen"] == EDGE_FENS["checkmate"]
    assert r["status"] == {"state": "checkmate", "is_game_over": True, "in_check": True, "winner": "black",
                           "claimable_draws": []}
    assert r["legal_moves"] == []
    assert move(None, "e2e4", *mate)["reason"] == {"code": "game_over", "message": "The game is already over."}


def test_stalemate():
    r = position(EDGE_FENS["stalemate"])
    assert r["status"] == {"state": "stalemate", "is_game_over": True, "in_check": False, "winner": None,
                           "claimable_draws": []}
    assert r["legal_moves"] == []


@pytest.mark.parametrize("name, state", [
    ("bare kings", "insufficient_material"), ("king and knight", "insufficient_material"),
    ("same colour bishops", "insufficient_material"), ("opposite colour bishops", "ongoing"),
    ("rook ending", "ongoing"),
])
def test_insufficient_material(name, state):
    r = position(EDGE_FENS[name])
    assert r["status"]["state"] == state
    assert r["status"]["is_game_over"] is (state != "ongoing")
    assert r["status"]["winner"] is None


def test_two_knights_are_not_insufficient_material():
    assert position("8/8/8/8/8/8/8/KNN4k w - - 0 1")["status"]["state"] == "ongoing"


def test_game_over_by_rule_still_lists_movable_pieces():
    """Known contradiction, preserved on purpose.

    openapi.yaml says `legal_moves` is empty when the game is over. The reference and
    the contract tests (`legal_moves == python-chess legal moves`) return the moves
    that are still physically possible in positions drawn by rule. /v1/move refuses
    them with `game_over`.
    """
    for name in ("bare kings", "same colour bishops", "seventy-five moves"):
        r = position(EDGE_FENS[name])
        assert r["status"]["is_game_over"] is True
        assert ucis(r) == sorted(m.uci() for m in chess.Board(EDGE_FENS[name]).legal_moves) != []
        assert move(EDGE_FENS[name], ucis(r)[0])["reason"]["code"] == "game_over"


def test_fifty_move_claim():
    assert position(EDGE_FENS["fifty moves, clock 98"])["status"]["claimable_draws"] == []
    # at 99 the side to move can claim by announcing a move that completes the fifty moves
    assert position(EDGE_FENS["fifty moves, clock 99"])["status"]["claimable_draws"] == ["fifty_moves"]
    r = position(EDGE_FENS["fifty moves, clock 100"])
    assert r["status"]["claimable_draws"] == ["fifty_moves"]
    assert r["status"]["state"] == "ongoing" and r["status"]["is_game_over"] is False  # a claim, not an ending
    assert r["position"]["halfmove_clock"] == 100


def test_fifty_move_clock_counts_history_and_resets_on_a_capture():
    fen = "8/8/8/8/8/5k2/7p/5K1R w - - 97 80"
    assert position(fen)["status"]["claimable_draws"] == []
    one = position(fen, "f1e1")
    assert one["position"]["halfmove_clock"] == 98 and one["status"]["claimable_draws"] == []
    two = position(fen, "f1e1", "f3f4")
    assert two["position"]["halfmove_clock"] == 99 and two["status"]["claimable_draws"] == ["fifty_moves"]
    captured = position(fen, "f1e1", "f3f4", "h1h2")  # Rxh2
    assert captured["position"]["halfmove_clock"] == 0 and captured["status"]["claimable_draws"] == []


def test_seventy_five_moves_ends_the_game():
    r = position(EDGE_FENS["seventy-five moves"])
    assert r["status"] == {"state": "seventyfive_moves", "is_game_over": True, "in_check": False, "winner": None,
                           "claimable_draws": []}


SHUFFLE = ["g1f3", "g8f6", "f3g1", "f6g8"]


def test_threefold_repetition_needs_the_history():
    with_history = position(None, *SHUFFLE, *SHUFFLE)
    assert with_history["status"]["claimable_draws"] == ["threefold_repetition"]
    assert with_history["status"]["is_game_over"] is False
    # the same board sent as a bare FEN: nothing to count
    fen_only = position(with_history["position"]["fen"])
    assert fen_only["position"]["fen"] == with_history["position"]["fen"]
    assert fen_only["status"]["claimable_draws"] == []


def test_threefold_can_be_claimed_one_move_early():
    # after seven moves Black can play Ng8 to reach the start position for the third time
    assert position(None, *SHUFFLE, *SHUFFLE[:3])["status"]["claimable_draws"] == ["threefold_repetition"]
    assert position(None, *SHUFFLE, *SHUFFLE[:2])["status"]["claimable_draws"] == []
    assert position(None, *SHUFFLE)["status"]["claimable_draws"] == []


def test_repetition_counts_castling_rights_not_just_the_board():
    fen = EDGE_FENS["castling both sides"]
    cycle = ["h1h2", "h8h7", "h2h1", "h7h8"]
    # after the first cycle the pieces are back but the kingside rights are gone: a new position
    twice = position(fen, *cycle, *cycle)
    assert twice["position"]["fen"].split()[0] == fen.split()[0]
    assert twice["status"]["claimable_draws"] == []
    assert position(fen, *cycle, *cycle, *cycle)["status"]["claimable_draws"] == ["threefold_repetition"]


def test_fivefold_repetition_ends_the_game():
    r = position(None, *SHUFFLE * 4)
    assert r["status"] == {"state": "fivefold_repetition", "is_game_over": True, "in_check": False,
                           "winner": None, "claimable_draws": []}
    assert position(None, *SHUFFLE * 3)["status"]["state"] == "ongoing"


# ---------------------------------------------------------------- SAN

def test_ambiguous_san_is_refused_and_disambiguated_san_is_accepted():
    fen = EDGE_FENS["ambiguous knights, file"]  # knights on c3 and g1 can both go to e2
    # the contract has no "ambiguous" code: text shaped like SAN that matches no single move is illegal_move
    assert move(fen, "Ne2", notation="san")["reason"] == {"code": "illegal_move",
                                                           "message": "'Ne2' is not a legal move here."}
    assert move(fen, "Nce2", notation="san")["move"] == {"uci": "c3e2", "san": "Nce2"}
    assert move(fen, "Nge2", notation="san")["move"] == {"uci": "g1e2", "san": "Nge2"}
    assert sans(position(fen))["c3e2"] == "Nce2"


def test_san_disambiguates_by_rank_when_files_match():
    fen = EDGE_FENS["ambiguous knights, rank"]  # knights on c3 and c5 can both go to e4
    assert sans(position(fen))["c3e4"] == "N3e4" and sans(position(fen))["c5e4"] == "N5e4"
    assert move(fen, "N5e4", notation="san")["move"]["uci"] == "c5e4"
    assert move(fen, "Ne4", notation="san")["reason"]["code"] == "illegal_move"


def test_san_input_also_accepts_long_algebraic_text():
    """python-chess reads "e2e4" and "Ng1-f3" as SAN too, so `notation: san` accepts them."""
    assert move(None, "e2e4", notation="san")["move"] == {"uci": "e2e4", "san": "e4"}
    assert move(None, "Ng1-f3", notation="san")["move"] == {"uci": "g1f3", "san": "Nf3"}
    assert move(None, "e2e5", notation="san")["reason"]["code"] == "illegal_move"


def test_san_input_is_lenient_about_check_marks():
    mate = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6"]
    for text in ("Qxf7#", "Qxf7", "Qxf7+"):
        assert move(None, text, *mate, notation="san")["move"] == {"uci": "h5f7", "san": "Qxf7#"}


# ---------------------------------------------------------------- invalid positions

@pytest.mark.parametrize("fen", [
    "not a fen",
    "",
    "8/8/8/8/8/8/8/8 w - - 0 1",                                        # no kings
    "4k3/8/8/8/8/8/8/3KK3 w - - 0 1",                                   # two white kings
    "4k3/8/8/8/8/8/4R3/4K3 w - - 0 1",                                  # the side not to move is in check
    "P3k3/8/8/8/8/8/8/4K3 w - - 0 1",                                   # pawn on the back rank
    "4k3/8/8/8/8/8/8/4K3 w KQ - 0 1",                                   # castling rights without rooks
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e3 0 1",        # en passant square with no pawn
    "rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",         # nine files
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP w KQkq - 0 1",                  # seven ranks
])
def test_invalid_fen(fen):
    with pytest.raises(ContractError) as raised:
        describe({"position": ref(fen)})
    assert raised.value.status == 422 and raised.value.code == "invalid_fen"
    assert not schema_errors("ErrorResponse", raised.value.body())


def test_illegal_move_in_history_names_the_move():
    with pytest.raises(ContractError) as raised:
        describe({"position": ref(None, "e2e4", "e7e5", "e4e5")})
    assert raised.value.status == 422
    assert raised.value.body() == {"error": {"code": "illegal_move_in_history",
                                             "message": "Move 3 (e4e5) is not legal in its position",
                                             "details": {"index": 2, "move": "e4e5"}}}


# ---------------------------------------------------------------- PGN

PGN_WITH_VARIATIONS = """[Event "Edge"]
[White "Student"]
[Black "Opponent"]
[Result "1-0"]

1. e4 {king's pawn} e5 2. Bc4 Nc6 3. Qh5 Nf6? (3... g6 {stops the mate} 4. Qf3 (4. Qd1 $6) 4... Nf6) 4. Qxf7# 1-0
"""


def nodes_by_id(response: dict) -> dict[str, dict]:
    return {node["id"]: node for node in response["nodes"]}


def test_pgn_variations_comments_and_nags():
    r = game({"pgn": PGN_WITH_VARIATIONS})
    assert not schema_errors("GameResponse", r)
    assert r["headers"]["White"] == "Student" and r["result"] == "1-0" and r["start_fen"] == START
    nodes = nodes_by_id(r)
    main = [nodes[i] for i in r["mainline"]]
    assert [n["move"]["san"] for n in main] == ["e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6", "Qxf7#"]
    assert [n["ply"] for n in main] == [1, 2, 3, 4, 5, 6, 7]
    assert all(n["is_mainline"] for n in main)
    assert main[0]["parent_id"] is None and main[0]["comment"] == "king's pawn"
    assert main[5]["nags"] == [2] and main[5]["comment"] is None  # "?" is NAG 2
    # 3. Qh5 has two replies: the game move first, then the variation
    replies = [nodes[i] for i in main[4]["children"]]
    assert [n["move"]["san"] for n in replies] == ["Nf6", "g6"]
    g6 = replies[1]
    assert g6["is_mainline"] is False and g6["comment"] == "stops the mate" and g6["ply"] == 6
    # the variation has its own continuation and a nested side line
    qf3, qd1 = [nodes[i] for i in g6["children"]]
    assert (qf3["move"]["san"], qd1["move"]["san"]) == ("Qf3", "Qd1")
    assert qd1["nags"] == [6] and qd1["children"] == []
    assert [nodes[i]["move"]["san"] for i in qf3["children"]] == ["Nf6"]
    assert len(r["nodes"]) == 11


def test_pgn_nodes_carry_a_position_ref_that_rebuilds_their_position():
    r = game({"pgn": PGN_WITH_VARIATIONS})
    for node in r["nodes"]:
        rebuilt = describe({"position": node["position"]})
        assert rebuilt["position"]["fen"] == node["fen_after"]
        assert node["position"]["moves"][-1] == node["move"]["uci"]
    final = nodes_by_id(r)[r["mainline"][-1]]
    assert describe({"position": final["position"]})["status"]["state"] == "checkmate"


def test_pgn_custom_starting_position():
    pgn = '[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4p3/2K5 b - - 3 57"]\n\n57... e1=N 58. Kd1 Nd3 *'
    r = game({"pgn": pgn})
    assert r["start_fen"] == "4k3/8/8/8/8/8/4p3/2K5 b - - 3 57" and r["result"] == "*"
    main = [nodes_by_id(r)[i] for i in r["mainline"]]
    assert [n["move"] for n in main] == [{"uci": "e2e1n", "san": "e1=N"}, {"uci": "c1d1", "san": "Kd1"},
                                         {"uci": "e1d3", "san": "Nd3"}]
    # node ply follows the game's move numbers (Black's 57th move is half-move 114)...
    assert [n["ply"] for n in main] == [114, 115, 116]
    # ...while a position's ply counts moves from start_fen
    assert describe({"position": main[-1]["position"]})["position"]["ply"] == 3
    assert main[0]["position"] == {"start_fen": r["start_fen"], "moves": ["e2e1n"]}


def test_pgn_without_headers_or_result():
    r = game({"pgn": "1. d4 d5 2. c4"})
    assert r["result"] == "*" and len(r["nodes"]) == 3 and r["mainline"] == ["n1", "n2", "n3"]


def test_pgn_long_game_does_not_overflow():
    pgn = " ".join(f"{i + 1}. {'Nf3 Nf6' if i % 2 == 0 else 'Ng1 Ng8'}" for i in range(600)) + " *"
    r = game({"pgn": pgn})
    assert len(r["nodes"]) == 1200 and r["mainline"][-1] == "n1200"
    assert len(r["nodes"][-1]["position"]["moves"]) == 1200


@pytest.mark.parametrize("pgn", ["1. e4 e5 2. Ke3 *", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Bxc7 *",
                                 '[FEN "4k3/8/8/8/8/2N5/8/4K1N1 w - - 0 1"]\n\n1. Ne2 *'])
def test_invalid_pgn(pgn):
    with pytest.raises(ContractError) as raised:
        game({"pgn": pgn})
    assert raised.value.status == 422 and raised.value.code == "invalid_pgn"
    assert not schema_errors("ErrorResponse", raised.value.body())

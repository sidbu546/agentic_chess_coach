"""v0.2 compatibility semantics: behaviour reproduced because the published contract requires it.

Each test pins down what the wire contract currently says, including where that is
known to be imperfect. These are records of contract debt, not endorsements. If the
contract changes, these tests are where the change shows up.
"""
from __future__ import annotations

import chess

from chess_service.handlers import contract_v02 as wire
from chess_service.handlers.move import play
from chess_service.handlers.position import describe
from chess_service.handlers.verify import verify
from chess_service.rules import relations
from chess_service.rules.board import build_board
from tests.corpus import EDGE_FENS
from tests.support import schema_errors


def position(fen: str, **include) -> dict:
    request = {"position": {"start_fen": fen, "moves": []}}
    if include:
        request["include"] = include
    return describe(request)


def facts(response: dict, kind: str) -> list[dict]:
    return [f for f in response["facts"] if f["kind"] == kind]


def piece(square: str, kind: str, color: str) -> dict:
    return {"square": square, "type": kind, "color": color}


def check(fen: str, *claims: dict) -> list[dict]:
    request = {"position": {"start_fen": fen, "moves": []},
               "claims": [{"id": str(i), **claim} for i, claim in enumerate(claims)]}
    assert not schema_errors("VerifyRequest", request)
    response = verify(request, None)
    assert not schema_errors("VerifyResponse", response)
    assert [r["id"] for r in response["results"]] == [str(i) for i in range(len(claims))]
    return response["results"]


# ---------------------------------------------------------------- pins

def test_absolute_pin_fact():
    r = position(EDGE_FENS["absolute pin, knight"], pieces=True)
    assert facts(r, "pin") == [{
        "kind": "pin", "pinned": piece("c3", "knight", "white"), "pinner": piece("b4", "bishop", "black"),
        "shielded": piece("e1", "king", "white"), "absolute": True, "ray": ["b4", "c3", "d2", "e1"]}]
    knight = next(p for p in r["pieces"] if p["piece"]["square"] == "c3")
    assert knight["legal_moves"] == [] and len(knight["attacks"]) == 8  # geometry and legality differ
    assert knight["pin"] == {"pinner": piece("b4", "bishop", "black"), "shielded": piece("e1", "king", "white"),
                             "absolute": True}


def test_relative_pin_is_reported_from_value_ordering_alone():
    """DEBT: v0.2 calls this a pin "that loses material on the ray". Nothing checks that.

    The fact is an alignment plus "the piece behind is nominally worth more".
    Here every bishop move is legal.
    """
    r = position(EDGE_FENS["relative pin, bishop shields rook"], pieces=True)
    assert facts(r, "pin") == [{
        "kind": "pin", "pinned": piece("d4", "bishop", "white"), "pinner": piece("d8", "queen", "black"),
        "shielded": piece("d1", "rook", "white"), "absolute": False,
        "ray": ["d8", "d7", "d6", "d5", "d4", "d3", "d2", "d1"]}]
    bishop = next(p for p in r["pieces"] if p["piece"]["square"] == "d4")
    assert len(bishop["legal_moves"]) == 13 and bishop["pin"]["absolute"] is False


def test_relative_pin_is_reported_even_when_the_pinned_piece_can_take_the_pinner():
    """DEBT: the "pinned" bishop on f3 can simply capture the bishop on g4."""
    fen = EDGE_FENS["relative pin, pinned piece can take the pinner"]
    r = position(fen)
    assert [(f["pinned"]["square"], f["pinner"]["square"], f["shielded"]["square"], f["absolute"])
            for f in facts(r, "pin")] == [("f3", "g4", "d1", False)]
    assert play({"position": {"start_fen": fen, "moves": []}, "move": "f3g4"})["move"] == {"uci": "f3g4", "san": "Bxg4"}


def test_no_pin_fact_unless_the_piece_behind_is_worth_more():
    equal = position(EDGE_FENS["equal value alignment"])  # Ba3, Nb2, Bc1: knight and bishop are both 300
    assert facts(equal, "pin") == []
    cheaper_behind = position(EDGE_FENS["queen in front of rook"])  # Rd8, Qd3, Rd1: a skewer shape, not a v0.2 pin
    assert facts(cheaper_behind, "pin") == []
    # the alignments exist in the rules layer either way; only the v0.2 selection differs
    board = build_board(EDGE_FENS["equal value alignment"])
    shields = [a for a in relations.alignments(board) if a.shields_own_piece]
    assert len(shields) == 1 and not wire.is_v02_pin(shields[0])


def test_a_piece_pinned_on_two_lines_shows_the_last_pin_in_the_piece_view():
    """DEBT: the per-piece view has room for one pin. The reference keeps the last in fact order."""
    r = position(EDGE_FENS["pinned from two directions"], pieces=True)
    assert [(f["pinner"]["square"], f["absolute"]) for f in facts(r, "pin")] == [("d8", False), ("a7", True)]
    knight = next(p for p in r["pieces"] if p["piece"]["square"] == "d4")
    assert knight["pin"] == {"pinner": piece("a7", "bishop", "black"), "shielded": piece("g1", "king", "white"),
                             "absolute": True}
    assert knight["legal_moves"] == []


def test_pinned_claim_follows_the_v02_pin_selection():
    relative = EDGE_FENS["relative pin, bishop shields rook"]
    results = check(relative, {"type": "pinned", "square": "d4"},
                    {"type": "pinned", "square": "d4", "absolute": False},
                    {"type": "pinned", "square": "d4", "absolute": True},
                    {"type": "pinned", "square": "d1"})
    assert [r["verdict"] for r in results] == ["supported", "supported", "refuted", "refuted"]
    assert results[0]["reason"] == "d4 is pinned" and results[0]["facts"][0]["absolute"] is False
    assert results[2] == {"id": "2", "verdict": "refuted", "reason": "d4 is not pinned"}  # no `facts` key when empty
    assert check(EDGE_FENS["equal value alignment"], {"type": "pinned", "square": "b2"})[0]["verdict"] == "refuted"


# ---------------------------------------------------------------- x-rays and hanging pieces

def test_xray_fact_needs_an_own_blocker_and_an_enemy_non_pawn_target():
    r = position(EDGE_FENS["relative pin, bishop shields rook"])
    assert facts(r, "xray") == [{"kind": "xray", "attacker": piece("d1", "rook", "white"),
                                 "blocker": piece("d4", "bishop", "white"), "target": piece("d8", "queen", "black")}]
    # in the starting position every slider looks through its own pawn at an enemy pawn: not reported
    assert facts(describe({"position": {"moves": []}}), "xray") == []
    # an enemy king as the target is reported (a discovered check is available in principle)
    discovered = position("4k3/8/8/8/8/8/4N3/4RK2 w - - 0 1")
    assert [(f["attacker"]["square"], f["blocker"]["square"], f["target"]["square"])
            for f in facts(discovered, "xray")] == [("e1", "e2", "e8")]


def test_hanging_uses_pin_aware_attackers_while_the_piece_view_is_geometric():
    r = position(EDGE_FENS["defender is pinned"], pieces=True)
    assert facts(r, "hanging") == [
        {"kind": "hanging", "piece": piece("d4", "knight", "white"), "attackers": [piece("c5", "pawn", "black")]},
        {"kind": "hanging", "piece": piece("e3", "bishop", "white"), "attackers": [piece("e8", "rook", "black")]}]
    knight = next(p for p in r["pieces"] if p["piece"]["square"] == "d4")
    assert knight["defended_by"] == [piece("e3", "bishop", "white")]  # geometric: the pinned bishop still "defends"
    results = check(EDGE_FENS["defender is pinned"], {"type": "hanging", "square": "d4"},
                    {"type": "hanging", "square": "c5"}, {"type": "defends", "from": "e3", "to": "d4"})
    assert [r["verdict"] for r in results] == ["supported", "refuted", "supported"]
    assert results[0]["facts"] == [facts(r, "hanging")[0]]


def test_fact_order_is_checks_pins_xrays_hanging_files():
    """The contract allows any order. The service keeps the reference's, so responses match byte for byte."""
    rank = {"check": 0, "pin": 1, "xray": 2, "hanging": 3, "open_file": 4, "semi_open_file": 4}
    seen = set()
    for fen in EDGE_FENS.values():
        kinds = [f["kind"] for f in position(fen)["facts"]]
        assert kinds == sorted(kinds, key=rank.get), fen
        seen.update(kinds)
    assert seen == set(rank)


def test_file_facts():
    r = position(EDGE_FENS["doubled and isolated pawns"])
    assert [f["file"] for f in facts(r, "open_file")] == ["c", "e"]
    assert [(f["file"], f["open_for"]) for f in facts(r, "semi_open_file")] == [
        ("b", "white"), ("d", "black"), ("f", "white"), ("g", "black"), ("h", "black")]


# ---------------------------------------------------------------- verify

def test_engine_backed_claims_are_unverifiable_without_an_engine():
    results = check(chess.STARTING_FEN,
                    {"type": "mate_in", "moves": 1, "winner": "white"},
                    {"type": "best_move", "move": "e2e4"},
                    {"type": "best_move", "move": "e2e4", "tolerance_cp": 50},
                    {"type": "better_than", "move": "e2e4", "than": "a2a3"},
                    {"type": "legal_move", "move": "e2e4"})
    assert results[:4] == [{"id": str(i), "verdict": "unverifiable", "reason": "engine unavailable"} for i in range(4)]
    assert results[4] == {"id": "4", "verdict": "supported", "reason": "e2e4 is legal"}


def test_engine_backed_claims_about_illegal_moves_are_also_unverifiable_for_now():
    """With an engine the reference refutes these outright ("... is not legal"). Without one it
    answers `unverifiable` before looking at the move, and Phase 1 matches that."""
    results = check(chess.STARTING_FEN, {"type": "best_move", "move": "e2e5"},
                    {"type": "better_than", "move": "e2e5", "than": "e2e4"})
    assert [r["verdict"] for r in results] == ["unverifiable", "unverifiable"]


def test_verify_mixes_rules_claims_in_request_order():
    results = check(EDGE_FENS["absolute pin, knight"],
                    {"type": "legal_move", "move": "c3e4"},
                    {"type": "in_check", "color": "white"},
                    {"type": "piece_on", "square": "b4", "piece_type": "bishop", "color": "black"},
                    {"type": "legal_line", "moves": ["a2a3", "b4c3", "b2c3"]},
                    {"type": "attacks", "from": "b4", "to": "e1"},
                    {"type": "material_balance", "balance_cp": 0},
                    {"type": "bishop_pair", "color": "black"},
                    {"type": "open_file", "file": "e", "open_for": None},
                    {"type": "doubled_pawns", "color": "white", "file": "c"},
                    {"type": "isolated_pawn", "square": "a2"},
                    {"type": "passed_pawn", "square": "d4"})
    assert [r["verdict"] for r in results] == [
        "refuted", "refuted", "supported", "supported", "refuted", "supported", "supported",
        "refuted", "refuted", "refuted", "refuted"]
    assert results[0]["facts"] == [{
        "kind": "pin", "pinned": piece("c3", "knight", "white"), "pinner": piece("b4", "bishop", "black"),
        "shielded": piece("e1", "king", "white"), "absolute": True, "ray": ["b4", "c3", "d2", "e1"]}]
    assert results[4]["reason"] == "b4 does not attack e1"  # the knight on c3 is in the way

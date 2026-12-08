"""Differential tests: the service against the contract reference (tools/chessref.py).

The reference produced the contract fixtures, so "same output as the reference" is
the strongest available definition of "preserves the contract". Outputs are compared
with `==`: same values, same order, errors included. That is stricter than the
contract, which lets `facts` come in any order.

Corpora are seeded, so every run compares exactly the same requests.
"""
from __future__ import annotations

import json
import os
import random
import subprocess
import sys

import chess
import pytest

from chess_service.handlers.game import game
from chess_service.handlers.move import play
from chess_service.handlers.position import describe
from chess_service.handlers.verify import verify as verify_with_pool
from tests import corpus
from tests.support import EXAMPLES, SERVICE_ROOT, outcome, reference, reference_verify, schema_errors


def verify(request: dict) -> dict:
    """Rules-only verify for differential tests against chessref(..., eng=None)."""
    return verify_with_pool(request, None)

INCLUDES = [
    None,
    {"pieces": True},
    {"legal_moves": False, "facts": False},
    {"legal_moves": True, "facts": True, "pieces": True},
    {"facts": False, "pieces": True},
]


def same(mine, theirs, request) -> None:
    assert mine == theirs, f"differs from the reference for request:\n{json.dumps(request)}"


def same_play(mine, theirs, request) -> None:
    """/v1/move must equal the reference, with one documented exception.

    Castling sent as "king takes own rook" (e1h1) is accepted by both. The reference
    echoes the text it was sent in `move.uci` while `next.moves` holds e1g1; the
    service echoes e1g1 in both places, which is what the contract tests require
    (`next.moves == moves + [move.uci]`).
    """
    if mine != theirs and mine[0] == theirs[0] == "ok" and mine[1]["legal"] and theirs[1]["legal"]:
        assert theirs[1]["move"]["uci"] == request["move"] != theirs[1]["next"]["moves"][-1]
        assert mine[1]["move"]["uci"] == mine[1]["next"]["moves"][-1]
        assert mine[1]["move"]["san"] in ("O-O", "O-O-O")
        theirs = ("ok", {**theirs[1], "move": mine[1]["move"]})
    same(mine, theirs, request)


def sampled_refs(seed: int, games: int) -> list[dict]:
    return list(corpus.edge_refs()) + list(corpus.position_refs(seed, games))


# ---------------------------------------------------------------- /v1/position

def test_position_matches_reference_on_fixture_positions():
    refs = [e["request"]["position"] for e in EXAMPLES if e["request"] and "position" in e["request"]]
    assert len(refs) == 32  # includes review-move + skills + opening-context + endgame-context + tablebase-probe fixtures
    for ref in refs:
        for include in INCLUDES:
            request = {"position": ref} if include is None else {"position": ref, "include": include}
            same(outcome(describe, request), outcome(reference.describe, request), request)


def test_position_matches_reference_on_edge_and_random_positions():
    rng = random.Random(64)
    refs = sampled_refs(seed=1, games=60)
    assert len(refs) > 400
    for ref in refs:
        request = {"position": ref, "include": {"pieces": True}}
        mine = outcome(describe, request)
        same(mine, outcome(reference.describe, request), request)
        assert mine[0] == "ok" and not schema_errors("PositionResponse", mine[1])
        include = rng.choice(INCLUDES)
        if include is not None:
            request = {"position": ref, "include": include}
            same(outcome(describe, request), outcome(reference.describe, request), request)


# ---------------------------------------------------------------- /v1/move

def test_move_matches_reference_for_legal_illegal_and_garbage_moves():
    rng = random.Random(65)
    compared = legal = illegal = 0
    for ref in sampled_refs(seed=2, games=30):
        board = corpus.board_of(ref)
        for text, notation in corpus.move_attempts(board, rng):
            request = {"position": ref, "move": text}
            if notation == "san" or rng.random() < 0.3:
                request["notation"] = notation
            mine = outcome(play, request)
            same_play(mine, outcome(reference.play, request), request)
            assert mine[0] == "ok" and not schema_errors("MoveResponse", mine[1])
            compared += 1
            legal += mine[1]["legal"]
            illegal += not mine[1]["legal"]
    assert compared > 3000 and legal > 800 and illegal > 800


def test_every_legal_move_matches_reference_on_edge_positions():
    """Exhaustive on the edge positions: every legal move, in UCI and in SAN.

    A move is accepted exactly when the game is not over. Positions drawn by rule
    (insufficient material, seventy-five moves) still have movable pieces, but
    /v1/move answers `game_over` there.
    """
    played = refused = 0
    for ref in corpus.edge_refs():
        board = corpus.board_of(ref)
        for move in list(board.legal_moves):
            for request in ({"position": ref, "move": move.uci()},
                            {"position": ref, "move": board.san(move), "notation": "san"}):
                mine = outcome(play, request)
                same_play(mine, outcome(reference.play, request), request)
                if board.is_game_over():
                    assert mine[1]["legal"] is False and mine[1]["reason"]["code"] == "game_over"
                    refused += 1
                else:
                    assert mine[1]["legal"] is True and mine[1]["move"]["uci"] == move.uci()
                    played += 1
    assert played > 1000 and refused > 20


def test_castling_written_as_king_takes_rook_is_the_one_documented_deviation():
    ref = {"start_fen": corpus.EDGE_FENS["castling both sides"], "moves": []}
    black = {"start_fen": corpus.EDGE_FENS["castling both sides"], "moves": ["a1b1"]}
    for position, sent, recorded, san in [(ref, "e1h1", "e1g1", "O-O"), (ref, "e1a1", "e1c1", "O-O-O"),
                                          (black, "e8h8", "e8g8", "O-O"), (black, "e8a8", "e8c8", "O-O-O")]:
        request = {"position": position, "move": sent}
        mine, theirs = play(request), reference.play(request)
        assert theirs["move"] == {"uci": sent, "san": san}  # the reference echoes the text it was sent
        assert mine["move"] == {"uci": recorded, "san": san}
        assert mine["next"]["moves"] == position["moves"] + [recorded] == theirs["next"]["moves"]
        assert {**theirs, "move": mine["move"]} == mine
        # the usual spelling is identical in both
        request = {"position": position, "move": recorded}
        assert play(request) == reference.play(request)


# ---------------------------------------------------------------- /v1/verify

def test_verify_matches_reference_for_all_claim_types():
    rng = random.Random(66)
    seen: dict[tuple[str, str], int] = {}
    for ref in sampled_refs(seed=3, games=40):
        board = corpus.board_of(ref)
        # make sure pieces the service reports as pinned or hanging are asked about
        described = describe({"position": ref})
        focus = [f["pinned"]["square"] for f in described["facts"] if f["kind"] == "pin"]
        focus += [f["piece"]["square"] for f in described["facts"] if f["kind"] == "hanging"]
        claims = corpus.claims_for(board, rng, [chess.parse_square(name) for name in focus])
        for batch in corpus.batches(claims):
            request = {"position": ref, "claims": batch}
            assert not schema_errors("VerifyRequest", request), schema_errors("VerifyRequest", request)
            mine = outcome(verify, request)
            same(mine, outcome(reference_verify, request), request)
            assert not schema_errors("VerifyResponse", mine[1])
            for claim, result in zip(batch, mine[1]["results"]):
                key = (claim["type"], result["verdict"])
                seen[key] = seen.get(key, 0) + 1

    # every rules-backed claim type was exercised both ways; engine-backed ones are unverifiable
    rules_types = ["legal_move", "legal_line", "piece_on", "attacks", "defends", "pinned", "hanging", "in_check",
                   "material_balance", "open_file", "bishop_pair", "doubled_pawns", "isolated_pawn", "passed_pawn"]
    for kind in rules_types:
        assert seen.get((kind, "supported"), 0) > 0, f"no supported {kind} claim in the corpus"
        assert seen.get((kind, "refuted"), 0) > 0, f"no refuted {kind} claim in the corpus"
        assert (kind, "unverifiable") not in seen
    for kind in ["mate_in", "best_move", "better_than"]:
        assert seen.get((kind, "unverifiable"), 0) > 0
        assert (kind, "supported") not in seen and (kind, "refuted") not in seen


# ---------------------------------------------------------------- /v1/game

def test_game_matches_reference_on_hand_written_pgns():
    for name, pgn in corpus.HAND_WRITTEN_PGNS.items():
        request = {"pgn": pgn}
        mine = outcome(game, request)
        same(mine, outcome(reference.game, request), request)
        if mine[0] == "ok":
            assert not schema_errors("GameResponse", mine[1]), name
        else:
            assert mine[1] == 422 and mine[2]["error"]["code"] == "invalid_pgn", name


def test_game_matches_reference_on_random_pgns_with_variations():
    rng = random.Random(67)
    with_variations = custom_start = 0
    for index in range(60):
        start = corpus.PLAYOUT_STARTS[index % len(corpus.PLAYOUT_STARTS)]
        request = {"pgn": corpus.random_pgn(rng, start)}
        mine = outcome(game, request)
        same(mine, outcome(reference.game, request), request)
        assert mine[0] == "ok" and not schema_errors("GameResponse", mine[1])
        with_variations += any(not node["is_mainline"] for node in mine[1]["nodes"])
        custom_start += mine[1]["start_fen"] != chess.STARTING_FEN
    assert with_variations > 20 and custom_start > 20


# ---------------------------------------------------------------- errors

BAD_POSITIONS = [
    {"start_fen": "not a fen", "moves": []},
    {"start_fen": "", "moves": []},
    {"start_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "moves": []},
    {"start_fen": "4k3/8/8/8/8/8/8/3KK3 w - - 0 1", "moves": []},
    {"start_fen": "4k3/8/8/8/8/8/4R3/4K3 w - - 0 1", "moves": []},
    {"start_fen": "P3k3/8/8/8/8/8/8/4K3 w - - 0 1", "moves": []},
    {"start_fen": "4k3/8/8/8/8/8/8/4K3 w KQ - 0 1", "moves": []},
    {"start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e3 0 1", "moves": []},
    {"start_fen": "rnbqkbnr/pppppppp/9/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "moves": []},
    {"start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1", "moves": []},
    {"start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "moves": []},
    {"moves": ["e2e4", "e7e5", "e4e5"]},
    {"moves": ["e2e5"]},
    {"moves": ["a1a1"]},
    {"moves": ["0000"]},
    {"moves": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "e1g1", "e8g8"]},
    {"start_fen": "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "moves": ["h8h7"]},
]


def test_bad_positions_give_the_same_error_as_the_reference():
    for ref in BAD_POSITIONS:
        calls = [
            (describe, reference.describe, {"position": ref}),
            (play, reference.play, {"position": ref, "move": "e2e4"}),
            (verify, reference_verify, {"position": ref, "claims": [{"id": "a", "type": "in_check", "color": "white"}]}),
        ]
        for mine_fn, reference_fn, request in calls:
            mine = outcome(mine_fn, request)
            same(mine, outcome(reference_fn, request), request)
            if mine[0] == "error":
                assert mine[1] == 422 and not schema_errors("ErrorResponse", mine[2])
    errors = [outcome(describe, {"position": ref})[0] for ref in BAD_POSITIONS]
    assert errors.count("error") == 16  # the bare board-only FEN is accepted, with defaults for the rest


# ---------------------------------------------------------------- determinism

_DIGEST_SCRIPT = """
import hashlib, json
from chess_service.handlers.position import describe
from chess_service.handlers.verify import verify as verify_with_pool
from chess_service.handlers.game import game
from tests import corpus
import random
def verify(request):
    return verify_with_pool(request, None)
rng = random.Random(5)
out = []
for ref in list(corpus.edge_refs()) + list(corpus.position_refs(9, 4)):
    out.append(describe({"position": ref, "include": {"pieces": True}}))
    out.append(verify({"position": ref, "claims": corpus.claims_for(corpus.board_of(ref), rng)[:20]}))
out.append(game({"pgn": corpus.HAND_WRITTEN_PGNS["variations"]}))
print(hashlib.sha256(json.dumps(out, sort_keys=False).encode()).hexdigest())
"""


def test_output_is_identical_across_processes_and_hash_seeds():
    """Byte-identical JSON, key order included, whatever the process's hash seed."""
    digests = set()
    for seed in ("0", "1", "4242"):
        env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(SERVICE_ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        run = subprocess.run([sys.executable, "-c", _DIGEST_SCRIPT], env=env, cwd=SERVICE_ROOT,
                             capture_output=True, text=True, check=True)
        digests.add(run.stdout.strip())
    assert len(digests) == 1 and len(next(iter(digests))) == 64


@pytest.mark.parametrize("ref", [{"moves": ["e2e4"]}, {"start_fen": corpus.EDGE_FENS["middlegame"], "moves": []}])
def test_handlers_do_not_mutate_the_request(ref):
    request = {"position": ref, "move": "e7e5"}
    before = json.dumps(request)
    play(request)
    describe({"position": ref})
    assert json.dumps(request) == before

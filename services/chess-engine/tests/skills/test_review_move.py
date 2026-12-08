"""Integration tests for /v1/review-move (requires Stockfish)."""
from __future__ import annotations

import json
from pathlib import Path

import chess
import pytest

from chess_service.skills.policy import DELTA, EPSILON
from chess_service.skills.review_move import review_move
from tests.support import schema_errors


pytestmark = pytest.mark.usefixtures("engine_pool")

CASES = Path(__file__).resolve().parents[4] / "eval/dataset/cases.jsonl"


def _case(cid: str) -> dict:
    for line in CASES.read_text().splitlines():
        row = json.loads(line)
        if row["id"] == cid:
            return row
    raise KeyError(cid)


def _run(engine_pool, fen: str, move: str):
    board = chess.Board(fen)
    out = review_move(board, move, engine_pool)
    wire = {"schema_version": "0.5.0", **out}
    assert not schema_errors("ReviewMoveResponse", wire), schema_errors("ReviewMoveResponse", wire)
    return out


def test_best_move_skips_extra_searches(engine_pool):
    board = chess.Board()
    for u in ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6"]:
        board.push_uci(u)
    out = review_move(board, "h5f7", engine_pool)
    assert out["verdict"] == "BEST"
    assert out["explanation"]["mode"] == "NONE"
    assert len(out["searches"]) == 1
    assert out["searches"][0]["role"] == "discovery"


def test_s2_near_equal_not_concrete(engine_pool):
    row = _case("s2_427b9d97f3")
    fen = row["position"]["start_fen"]
    out = _run(engine_pool, fen, row["ground_truth"]["move_a_uci"])
    assert out["verdict"] in {"BEST", "EFFECTIVELY_EQUAL", "SLIGHTLY_WORSE"}
    assert out["explanation"]["mode"] != "CONCRETE"
    assert out["explanation"]["anchor"] is None


def test_s3_quiet_mistake_is_gradual(engine_pool):
    row = _case("s3_08b9ae0fd9")
    out = _run(engine_pool, row["position"]["start_fen"], row["ground_truth"]["played_uci"])
    assert out["verdict"] == "MEANINGFULLY_WORSE"
    assert out["gap"]["expected_delta"] >= DELTA - 0.01
    assert out["explanation"]["mode"] == "GRADUAL"
    assert out["explanation"]["anchor"] is None


def test_s1_missed_mate_is_concrete(engine_pool):
    row = _case("s1_9531d8113b")
    out = _run(engine_pool, row["position"]["start_fen"], row["ground_truth"]["contrast_uci"])
    assert out["verdict"] == "MEANINGFULLY_WORSE"
    assert out["explanation"]["mode"] == "CONCRETE"
    assert out["explanation"]["anchor"]["kind"] == "MATE"


def test_slight_opening_move(engine_pool):
    out = _run(engine_pool, chess.STARTING_FEN, "a2a3")
    assert out["verdict"] == "SLIGHTLY_WORSE"
    assert out["explanation"]["mode"] == "SLIGHT_ONLY"
    assert EPSILON <= out["gap"]["expected_delta"] < DELTA
    assert all(s["role"] != "forcedness" for s in out["searches"])
    assert all(s["role"] != "refutation" for s in out["searches"])


def test_http_review_move_endpoint(client):
    health = client.get("/v1/health").json()
    if health.get("status") != "ok":
        pytest.skip("engine not available")
    body = {"position": {"moves": []}, "move": "e2e4"}
    assert not schema_errors("ReviewMoveRequest", body)
    r = client.post("/v1/review-move", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["schema_version"] == "0.5.0"
    assert data["policy"]["nodes"] == 150_000
    assert data["policy"]["epsilon"] == EPSILON
    assert data["policy"]["delta"] == DELTA
    assert not schema_errors("ReviewMoveResponse", data)

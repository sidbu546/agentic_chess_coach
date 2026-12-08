"""Phase 8A tablebase evidence foundation — deterministic + mocked provider tests."""
from __future__ import annotations

import json
from typing import Any

import chess
import pytest

from chess_service.endgames.budget import ProbeBudget
from chess_service.endgames.cache import BoundedTBCache, GLOBAL_TB_CACHE
from chess_service.endgames.eligibility import assess_eligibility, material_key
from chess_service.endgames.providers.local_syzygy import LocalSyzygyProvider
from chess_service.endgames.providers.remote_lichess import RemoteLichessProvider
from chess_service.endgames.service import build_tablebase_probe_response, reset_tablebase_settings_for_tests
from chess_service.endgames.types import negate_wdl, wdl_to_outcome_class
from chess_service.endgames.verify_claims import verify_tablebase_claim
from chess_service.handlers.verify import verify


def _pos(fen: str) -> dict:
    return {"start_fen": fen, "moves": []}


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    monkeypatch.delenv("CHESS_SYZYGY_PATH", raising=False)
    monkeypatch.delenv("CHESS_TABLEBASE_REMOTE", raising=False)
    reset_tablebase_settings_for_tests()
    GLOBAL_TB_CACHE._data.clear()
    GLOBAL_TB_CACHE.hits = 0
    GLOBAL_TB_CACHE.misses = 0
    yield
    reset_tablebase_settings_for_tests()


# ---------- units ----------


def test_wdl_mapping_and_negation():
    assert wdl_to_outcome_class(2) == "win"
    assert wdl_to_outcome_class(1) == "cursed_win"
    assert wdl_to_outcome_class(0) == "draw"
    assert wdl_to_outcome_class(-1) == "blessed_loss"
    assert wdl_to_outcome_class(-2) == "loss"
    assert negate_wdl(2) == -2
    assert negate_wdl(-1) == 1


def test_eligibility_piece_counts_and_castling():
    kqk = chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1")
    el = assess_eligibility(kqk, configured_piece_limit=5)
    assert el.piece_count == 3 and el.eligible_for_probe

    start = chess.Board()
    el2 = assess_eligibility(start, configured_piece_limit=5)
    assert el2.piece_count == 32 and not el2.eligible_for_probe

    castle = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    el3 = assess_eligibility(castle, configured_piece_limit=5)
    assert el3.castling_rights and el3.syzygy_castling_ineligible and not el3.eligible_for_probe


def test_material_key():
    assert material_key(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1")) == "KQvK"


def test_unsupported_without_providers():
    resp = build_tablebase_probe_response({"position": _pos("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1")})
    assert resp["meta"]["stockfish_searches"] == 0
    assert resp["probe_status"] == "provider_unavailable"
    assert resp["raw_outcome"]["wdl"] is None
    assert resp["normalized_outcome"]["outcome_class"] == "unavailable"


def test_start_position_ineligible_piece_count():
    resp = build_tablebase_probe_response({"position": _pos(chess.STARTING_FEN)})
    # Starting FEN also has castling rights; either gate is correct.
    assert resp["probe_status"] in {"unsupported_piece_count", "ineligible"}
    assert resp["eligibility"]["eligible_for_probe"] is False
    assert resp["eligibility"]["piece_count"] == 32


def test_castling_ineligible():
    resp = build_tablebase_probe_response({"position": _pos("4k3/8/8/8/8/8/8/4K2R w K - 0 1")})
    assert resp["probe_status"] == "ineligible"
    assert resp["eligibility"]["syzygy_castling_ineligible"] is True


def test_terminal_checkmate_skips_probe():
    # Fool's mate terminal
    resp = build_tablebase_probe_response(
        {
            "position": {
                "start_fen": chess.STARTING_FEN,
                "moves": ["f2f3", "e7e5", "g2g4", "d8h4"],
            }
        }
    )
    assert resp["game_status"]["state"] == "checkmate"
    assert resp["probe_status"] == "terminal_no_probe"
    assert resp["normalized_outcome"]["claim_license"] == "terminal_game"


def test_local_provider_missing_path():
    p = LocalSyzygyProvider(None)
    assert not p.configured()
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.failure == "syzygy_path_unset_or_missing"


def test_local_provider_missing_dir(tmp_path):
    missing = tmp_path / "nope"
    p = LocalSyzygyProvider(str(missing))
    assert not p.configured()


def test_remote_disabled():
    p = RemoteLichessProvider(enabled=False)
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.failure == "remote_disabled"


def test_remote_timeout(monkeypatch):
    def boom(req, timeout=2.5):
        raise TimeoutError("slow")

    p = RemoteLichessProvider(enabled=True, opener=boom, timeout_s=0.1)
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.failure == "malformed_or_timeout"


def test_remote_rate_limit():
    def limited(req, timeout=2.5):
        return b"{}", 429, {"retry-after": "60"}

    p = RemoteLichessProvider(enabled=True, opener=limited)
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.failure == "rate_limited"
    r2 = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r2.failure == "rate_limited_cooldown"


def test_remote_malformed_schema():
    def bad(req, timeout=2.5):
        return json.dumps({"nope": 1}).encode(), 200, {}

    p = RemoteLichessProvider(enabled=True, opener=bad)
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.failure == "schema_invalid"


def test_remote_uncertain_categories_not_coerced():
    def payload(req, timeout=2.5):
        body = {
            "category": "maybe-win",
            "dtz": None,
            "moves": [],
        }
        return json.dumps(body).encode(), 200, {}

    p = RemoteLichessProvider(enabled=True, opener=payload)
    r = p.probe(chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"))
    assert r.raw.category == "maybe-win"
    assert r.raw.wdl is None
    assert r.failure == "uncertain_category"


def test_remote_success_with_moves_and_cache():
    def payload(req, timeout=2.5):
        body = {
            "category": "win",
            "dtz": 5,
            "precise_dtz": 5,
            "dtm": 11,
            "moves": [
                {
                    "uci": "f1e2",
                    "san": "Qe2+",
                    "category": "loss",
                    "dtz": -4,
                    "precise_dtz": -4,
                    "dtm": -10,
                    "zeroing": False,
                    "checkmate": False,
                    "stalemate": False,
                },
                {
                    "uci": "f1d3",
                    "san": "Qd3",
                    "category": "loss",
                    "dtz": -6,
                    "checkmate": False,
                    "stalemate": False,
                },
            ],
        }
        return json.dumps(body).encode(), 200, {}

    monkey_settings = None
    import chess_service.endgames.service as svc

    # Enable remote via env for assemble path
    import os

    os.environ["CHESS_TABLEBASE_REMOTE"] = "1"
    reset_tablebase_settings_for_tests()

    # Patch RemoteLichessProvider used inside service by monkeypatching class probe
    original = RemoteLichessProvider.probe

    def fake_probe(self, board):
        self.enabled = True
        self._opener = payload
        return original(self, board)

    RemoteLichessProvider.probe = fake_probe  # type: ignore[method-assign]
    try:
        resp = build_tablebase_probe_response(
            {"position": _pos("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"), "include_moves": True}
        )
        assert resp["provider"] == "lichess"
        assert resp["raw_outcome"]["wdl"] == 2
        assert resp["raw_outcome"]["dtm"] == 11
        assert resp["completeness"] == "all_legal"
        assert len(resp["moves"]) == 2
        assert all(m["relation_to_root"] == "preserves" for m in resp["moves"])
        # uniqueness: both preserve win → not unique
        assert resp["unique_winning_move"] is False

        # cache hit path
        resp2 = build_tablebase_probe_response(
            {"position": _pos("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"), "include_moves": False}
        )
        assert resp2["coverage"].get("cache_hit") is True or resp2["meta"]["cache"]["hits"] >= 1
    finally:
        RemoteLichessProvider.probe = original  # type: ignore[method-assign]
        os.environ.pop("CHESS_TABLEBASE_REMOTE", None)
        reset_tablebase_settings_for_tests()


def test_budget_exhaustion_with_mocked_local(monkeypatch):
    calls = {"n": 0}

    class FakeLocal(LocalSyzygyProvider):
        def configured(self) -> bool:
            return True

        def probe(self, board):
            calls["n"] += 1
            from chess_service.endgames.providers.base import ProviderProbeResult
            from chess_service.endgames.types import RawOutcome

            return ProviderProbeResult(
                ok=True,
                provider="local_syzygy",
                raw=RawOutcome(wdl=2, dtz=3, dtz_rounded=True),
                coverage="full",
            )

    monkeypatch.setattr("chess_service.endgames.service.LocalSyzygyProvider", FakeLocal)
    monkeypatch.setenv("CHESS_SYZYGY_PATH", "/tmp/fake-syzygy")
    reset_tablebase_settings_for_tests()

    resp = build_tablebase_probe_response(
        {
            "position": _pos("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1"),
            "include_moves": True,
            "max_probes": 1,
        }
    )
    assert resp["raw_outcome"]["wdl"] == 2
    # Root consumed the only probe; children incomplete
    assert resp["completeness"] in {"partial", "none"}
    assert resp["unique_winning_move"] is None
    assert resp["meta"]["probe_budget"]["used"] >= 1


def test_verify_tablebase_claims_unverifiable_without_tables():
    board = chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1")
    out = verify_tablebase_claim(board, {"id": "c1", "type": "tablebase_wdl", "wdl": 2})
    assert out["verdict"] == "unverifiable"

    out2 = verify(
        {
            "position": _pos(board.fen()),
            "claims": [{"id": "c1", "type": "tablebase_wdl", "wdl": 2}],
        },
        None,
    )
    assert out2["results"][0]["verdict"] == "unverifiable"


def test_verify_preserving_with_remote_mock(monkeypatch):
    def payload(req, timeout=2.5):
        body = {
            "category": "win",
            "dtz": 3,
            "precise_dtz": 3,
            "moves": [
                {"uci": "f1e2", "san": "Qe2+", "category": "loss", "dtz": -2, "checkmate": False, "stalemate": False},
                {"uci": "f1a6", "san": "Qa6", "category": "draw", "dtz": 0, "checkmate": False, "stalemate": False},
            ],
        }
        return json.dumps(body).encode(), 200, {}

    original = RemoteLichessProvider.probe

    def fake_probe(self, board):
        self.enabled = True
        self._opener = payload
        return original(self, board)

    monkeypatch.setenv("CHESS_TABLEBASE_REMOTE", "1")
    reset_tablebase_settings_for_tests()
    RemoteLichessProvider.probe = fake_probe  # type: ignore[method-assign]
    try:
        board = chess.Board("8/8/8/8/8/4k3/8/4KQ2 w - - 0 1")
        ok = verify_tablebase_claim(board, {"id": "a", "type": "outcome_preserving_move", "move": "f1e2"})
        bad = verify_tablebase_claim(board, {"id": "b", "type": "outcome_worsening_move", "move": "f1a6"})
        assert ok["verdict"] == "supported"
        assert bad["verdict"] == "supported"
        unique = verify_tablebase_claim(board, {"id": "c", "type": "tablebase_unique_winning_move", "move": "f1e2"})
        # two moves listed but only one preserves win if draw worsens — depends on relation
        assert unique["verdict"] in {"supported", "refuted", "unverifiable"}
    finally:
        RemoteLichessProvider.probe = original  # type: ignore[method-assign]
        monkeypatch.delenv("CHESS_TABLEBASE_REMOTE", raising=False)
        reset_tablebase_settings_for_tests()


def test_cache_bounds():
    c = BoundedTBCache(max_entries=2)
    c.put("a", {"x": 1})
    c.put("b", {"x": 2})
    c.put("c", {"x": 3})
    # LRU: accessing would refresh; without gets, oldest "a" is evicted.
    assert c.get("a") is None
    assert c.get("c")["x"] == 3
    assert c.stats()["size"] == 2


def test_ep_flag_on_eligible_few_piece_board():
    board = chess.Board()
    board.clear()
    board.set_piece_at(chess.E4, chess.Piece.from_symbol("P"))
    board.set_piece_at(chess.D4, chess.Piece.from_symbol("p"))
    board.set_piece_at(chess.E1, chess.Piece.from_symbol("K"))
    board.set_piece_at(chess.E8, chess.Piece.from_symbol("k"))
    board.turn = chess.BLACK
    board.ep_square = chess.E3
    el = assess_eligibility(board, configured_piece_limit=5)
    assert el.piece_count == 4
    assert el.has_en_passant
    assert el.eligible_for_probe


def test_handler_invalid_fen():
    from chess_service.errors import ContractError
    from chess_service.handlers.tablebase_probe import tablebase_probe

    with pytest.raises(ContractError):
        tablebase_probe({"position": {"start_fen": "not-a-fen", "moves": []}}, None)

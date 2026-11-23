"""Integration tests against real Stockfish 17.1."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import chess
import pytest

from chess_service.engine.budgets import from_contract
from chess_service.engine.cache import SearchCache
from chess_service.engine.search import analyse, compare_at_root, line_for_move
from chess_service.engine.types import LimitSpec, SearchRequest
from chess_service.engine.window import analysis_window
from chess_service.handlers import analyze as analyze_handler
from chess_service.handlers import compare as compare_handler
from chess_service.handlers import verify as verify_handler
from chess_service.rules.board import build_board
from tests.support import schema_errors

pytestmark = pytest.mark.stockfish

SCHOLAR = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6"]
ITALIAN = ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "g8f6"]


def test_engine_id_is_stockfish_17_1(engine_pool):
    assert engine_pool.engine_id is not None
    assert engine_pool.engine_id.as_wire() == {"name": "Stockfish", "version": "17.1"}


def test_start_position_multipv(engine_pool):
    board = chess.Board()
    result = analyse(engine_pool, board, {"depth": 10, "multipv": 3})
    assert len(result.lines) == 3
    assert [line.rank for line in result.lines] == [1, 2, 3]
    for line in result.lines:
        assert line.pv[0] in board.legal_moves


def test_mate_in_one(engine_pool):
    board = build_board(None, SCHOLAR)
    result = analyse(engine_pool, board, {"depth": 16, "multipv": 3})
    top = result.lines[0]
    assert top.pv[0].uci() == "h5f7"
    assert top.mate == 1
    assert top.score_white == {"type": "mate", "value": 1, "pov": "white"}


def test_root_restricted_search_only_returns_requested_moves(engine_pool):
    board = chess.Board()
    roots = ["e2e4", "d2d4", "g1f3"]
    limit, _ = from_contract({"depth": 10})
    window = analysis_window(board)
    result = engine_pool.search(SearchRequest(
        window_fen=window.fen, moves=window.moves, limit=limit, multipv=3, root_moves=tuple(roots)))
    assert {line.pv[0].uci() for line in result.lines} <= set(roots)
    assert len(result.lines) == 3


def test_compare_at_root_shares_one_restricted_search(engine_pool):
    board = build_board(None, ITALIAN)
    discovery, restricted = compare_at_root(engine_pool, board, ["f3g5", "d2d3", "c4f7"], {"depth": 12})
    assert discovery.lines
    best = discovery.lines[0].pv[0].uci()
    assert line_for_move(restricted, best) is not None
    for uci in ("f3g5", "d2d3", "c4f7"):
        assert line_for_move(restricted, uci) is not None or board.is_checkmate()


def test_history_changes_cache_key(engine_pool):
    # Same board, different quiet history before the last irreversible cut? Use quiet moves after pawn move.
    a = build_board(None, ["e2e4", "e7e5", "g1f3"])
    b = build_board(None, ["e2e4", "e7e5", "b1c3"])  # different quiet move
    wa, wb = analysis_window(a), analysis_window(b)
    assert (wa.fen, wa.moves) != (wb.fen, wb.moves)
    limit = LimitSpec(depth=8)
    ra = engine_pool.search(SearchRequest(window_fen=wa.fen, moves=wa.moves, limit=limit, multipv=1))
    rb = engine_pool.search(SearchRequest(window_fen=wb.fen, moves=wb.moves, limit=limit, multipv=1))
    assert ra.from_cache is False and rb.from_cache is False
    # Repeat a → cache hit
    ra2 = engine_pool.search(SearchRequest(window_fen=wa.fen, moves=wa.moves, limit=limit, multipv=1))
    assert ra2.from_cache is True


def test_cache_misses_on_limit_multipv_and_roots(engine_pool):
    board = chess.Board()
    window = analysis_window(board)
    base = SearchRequest(window_fen=window.fen, moves=window.moves, limit=LimitSpec(depth=8), multipv=1)
    engine_pool.search(base)
    assert engine_pool.search(SearchRequest(
        window_fen=window.fen, moves=window.moves, limit=LimitSpec(depth=9), multipv=1)).from_cache is False
    assert engine_pool.search(SearchRequest(
        window_fen=window.fen, moves=window.moves, limit=LimitSpec(depth=8), multipv=2)).from_cache is False
    assert engine_pool.search(SearchRequest(
        window_fen=window.fen, moves=window.moves, limit=LimitSpec(depth=8), multipv=1,
        root_moves=("e2e4", "d2d4"))).from_cache is False


def test_cache_rejects_truncated(engine_pool):
    cache = SearchCache(8)
    board = chess.Board()
    window = analysis_window(board)
    result = engine_pool.search(SearchRequest(
        window_fen=window.fen, moves=window.moves, limit=LimitSpec(depth=6), multipv=1))
    # Force a truncated put attempt
    truncated = result.__class__(
        id=result.id, lines=result.lines, depth=result.depth, nodes=result.nodes, time_ms=result.time_ms,
        engine=result.engine, truncated=True, stable=result.stable, from_cache=False)
    key = ("x",)
    cache.put(key, truncated)
    assert cache.get(key) is None


def test_concurrent_analyze_requests_do_not_cancel_each_other(engine_pool):
    board = chess.Board()

    def one(i: int):
        return analyse(engine_pool, board, {"depth": 10, "multipv": 2})

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(one, i) for i in range(6)]
        results = [f.result(timeout=60) for f in as_completed(futures)]
    assert len(results) == 6
    assert all(len(r.lines) == 2 for r in results)
    assert not engine_pool.degraded


def test_handlers_analyze_compare_verify(engine_pool):
    analyze_body = analyze_handler.analyze(
        {"position": {"moves": SCHOLAR}, "limits": {"depth": 16, "multipv": 3}}, engine_pool)
    assert not schema_errors("AnalyzeResponse", analyze_body)
    assert analyze_body["analysis"]["candidates"][0]["move"]["uci"] == "h5f7"

    compare_body = compare_handler.compare(
        {"position": {"moves": ITALIAN}, "moves": ["f3g5", "d2d3", "c4f7"], "limits": {"depth": 12}},
        engine_pool)
    assert not schema_errors("CompareResponse", compare_body)
    assert [line["move"]["uci"] for line in compare_body["lines"]] == ["f3g5", "d2d3", "c4f7"]
    assert all(line["loss_cp"] == 0 for line in compare_body["lines"] if line["is_best"])

    verify_body = verify_handler.verify(
        {"position": {"moves": SCHOLAR}, "limits": {"depth": 16}, "claims": [
            {"id": "m1", "type": "mate_in", "moves": 1, "winner": "white"},
            {"id": "m2", "type": "best_move", "move": "h5f7"},
            {"id": "m3", "type": "better_than", "move": "d2d3", "than": "h5f7"},
            {"id": "m4", "type": "legal_line", "moves": ["h5f7", "e8e7"]},
        ]},
        engine_pool)
    assert [(r["id"], r["verdict"]) for r in verify_body["results"]] == [
        ("m1", "supported"), ("m2", "supported"), ("m3", "refuted"), ("m4", "refuted")]


def test_kill_and_restart(engine_pool):
    engine_pool._worker.kill()
    assert not engine_pool._worker.alive
    # Next search should restart.
    result = analyse(engine_pool, chess.Board(), {"depth": 8, "multipv": 1})
    assert result.lines
    assert not engine_pool.degraded


def test_node_limited_search_is_deterministic_enough(engine_pool):
    board = chess.Board()
    a = analyse(engine_pool, board, {"nodes": 50_000, "multipv": 1})
    engine_pool.cache.clear()
    b = analyse(engine_pool, board, {"nodes": 50_000, "multipv": 1})
    assert a.lines[0].pv[0] == b.lines[0].pv[0]

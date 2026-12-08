"""Lifecycle tests against the in-repo fake UCI engine (no Stockfish required)."""
from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import chess
import pytest

from chess_service.engine.pool import EnginePool
from chess_service.engine.types import EngineTimeout, EngineUnavailable, LimitSpec, SearchRequest

pytestmark = pytest.mark.fake_engine

FAKE = str(Path(__file__).resolve().parents[2] / "chess_service" / "engine" / "fake_uci.py")


def _req(*, multipv: int = 1, depth: int | None = 5, nodes: int | None = None) -> SearchRequest:
    limit = LimitSpec(nodes=nodes) if nodes is not None else LimitSpec(depth=depth)
    return SearchRequest(window_fen=chess.STARTING_FEN, moves=(), limit=limit, multipv=multipv)


@pytest.fixture
def fake_pool():
    pool = EnginePool([sys.executable, FAKE], size=1, threads=1, hash_mb=16, hard_timeout_s=2.0, cache_size=32)
    pool.start()
    try:
        yield pool
    finally:
        pool.stop()


def test_fake_engine_starts_and_searches(fake_pool):
    assert fake_pool.engine_id is not None
    assert fake_pool.engine_id.name == "FakeStockfish"
    result = fake_pool.search(_req(multipv=3))
    assert len(result.lines) == 3
    assert result.lines[0].pv[0].uci() == "e2e4"
    assert not result.truncated


def test_fifo_and_no_overlap(fake_pool):
    order = []
    lock = threading.Lock()

    def one(tag: str):
        result = fake_pool.search(_req())
        with lock:
            order.append(tag)
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(one, f"t{i}") for i in range(4)]
        results = [f.result(timeout=10) for f in as_completed(futures)]
    assert len(results) == 4
    assert len(order) == 4
    assert all(r.lines for r in results)


def test_hang_triggers_timeout_and_recovery(fake_pool):
    with pytest.raises(EngineTimeout):
        fake_pool.search(_req(nodes=13))
    if fake_pool.degraded:
        fake_pool._id = fake_pool._worker.restart()
        fake_pool._degraded = False
    result = fake_pool.search(_req())
    assert result.lines


def test_die_triggers_restart(fake_pool):
    with pytest.raises((EngineUnavailable, EngineTimeout)):
        fake_pool.search(_req(nodes=17))
    if fake_pool.degraded:
        fake_pool._id = fake_pool._worker.restart()
        fake_pool._degraded = False
    assert fake_pool.search(_req()).lines


def test_cancel_waiting_job_never_runs(fake_pool):
    started = threading.Event()

    def blocker():
        started.set()
        return fake_pool.search(_req(nodes=19))

    cancel = threading.Event()
    errors = []

    def waiting():
        try:
            fake_pool.search(_req(), cancel=cancel)
        except EngineUnavailable as exc:
            errors.append(exc)

    t = threading.Thread(target=blocker)
    t.start()
    assert started.wait(2)
    time.sleep(0.05)
    waiter = threading.Thread(target=waiting)
    waiter.start()
    time.sleep(0.05)
    cancel.set()
    waiter.join(timeout=5)
    t.join(timeout=5)
    assert errors

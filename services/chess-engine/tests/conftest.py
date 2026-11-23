from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from chess_service.api.app import create_app
from chess_service.config import Settings, resolve_stockfish_path

STOCKFISH_PATH = resolve_stockfish_path()
HAS_STOCKFISH = bool(STOCKFISH_PATH)


def pytest_configure(config):
    config.addinivalue_line("markers", "stockfish: needs a real Stockfish 17.1 binary")
    config.addinivalue_line("markers", "fake_engine: uses the in-repo fake UCI engine")


@pytest.fixture(scope="session")
def stockfish_path() -> str:
    if not HAS_STOCKFISH:
        pytest.skip("Stockfish binary not available (set STOCKFISH_PATH or unpack 17.1 into third_party/)")
    return STOCKFISH_PATH  # type: ignore[return-value]


@pytest.fixture(scope="session")
def client():
    """Application with Stockfish when available, otherwise rules-only (degraded)."""
    settings = Settings(
        stockfish_path=STOCKFISH_PATH,
        require_stockfish_17_1=bool(STOCKFISH_PATH),
    )
    with TestClient(create_app(settings), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def client_no_engine():
    """Application with engine forced off."""
    settings = Settings(stockfish_path=None, require_stockfish_17_1=False)
    with TestClient(create_app(settings), raise_server_exceptions=False) as test_client:
        assert test_client.app.state.pool is None
        yield test_client


@pytest.fixture
def engine_pool(stockfish_path: str):
    from chess_service.engine.pool import EnginePool

    pool = EnginePool(stockfish_path, size=1, threads=1, hash_mb=16, hard_timeout_s=15.0, cache_size=64)
    pool.start()
    try:
        yield pool
    finally:
        pool.stop()

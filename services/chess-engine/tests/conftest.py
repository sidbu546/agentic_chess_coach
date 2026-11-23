from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from chess_service.api.app import create_app
from chess_service.config import Settings


@pytest.fixture(scope="session")
def client() -> TestClient:
    """The real application, served in-process."""
    return TestClient(create_app(Settings()), raise_server_exceptions=False)

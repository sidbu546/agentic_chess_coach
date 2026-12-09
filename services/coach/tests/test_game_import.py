"""Phase 9D — game URL import allowlist / SSRF guards."""
from __future__ import annotations

import pytest

from coach.game_import import GameImportError, _validate_url, import_game_url


def test_rejects_http_and_unknown_hosts():
    with pytest.raises(GameImportError) as e:
        _validate_url("http://lichess.org/abcdefgh")
    assert e.value.code == "invalid_url"

    with pytest.raises(GameImportError) as e2:
        _validate_url("https://evil.example/game/1")
    assert e2.value.code == "unsupported_provider"


def test_rejects_ip_literal_hosts():
    with pytest.raises(GameImportError):
        _validate_url("https://127.0.0.1/abcdefgh")


def test_parses_lichess_and_chesscom_paths():
    assert _validate_url("https://lichess.org/abcdefgh").hostname == "lichess.org"
    assert _validate_url("https://www.chess.com/game/live/12345").path.endswith("12345")


def test_unsupported_chesscom_shape():
    import asyncio

    with pytest.raises(GameImportError) as e:
        asyncio.run(import_game_url("https://www.chess.com/game/computer/1"))
    assert e.value.code == "invalid_url"

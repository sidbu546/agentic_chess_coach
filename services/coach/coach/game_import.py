"""Fetch public game PGNs from allowlisted providers (Phase 9D).

SSRF-safe: only HTTPS to explicit host allowlist, no redirects off-allowlist,
response size and timeout limits. No auth, no scraping of private pages.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlparse

import httpx

MAX_BYTES = 1_500_000
TIMEOUT_S = 12.0

ALLOWED_HOSTS = frozenset(
    {
        "lichess.org",
        "www.lichess.org",
        "api.chess.com",
        "www.chess.com",
    }
)

_LICHESS_PATH = re.compile(r"^/(?:game/export/)?([a-zA-Z0-9]{8})(?:/|$|\?)")
_CHESSCOM_PATH = re.compile(r"^/game/(live|daily)/(\d+)/?$")


class GameImportError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _validate_url(url: str) -> Any:
    raw = (url or "").strip()
    if not raw:
        raise GameImportError("invalid_url", "URL is empty.")
    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise GameImportError("invalid_url", "Only https:// game URLs are supported.")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise GameImportError(
            "unsupported_provider",
            f"Unsupported host {host!r}. Supported: Lichess and Chess.com public game links.",
        )
    # Block literal IPs even if somehow present.
    try:
        ipaddress.ip_address(host)
        raise GameImportError("invalid_url", "IP address destinations are not allowed.")
    except ValueError:
        pass
    return parsed


async def _get(url: str, *, accept: str | None = None) -> httpx.Response:
    headers = {"User-Agent": "KnightLife-GameImport/9D"}
    if accept:
        headers["Accept"] = accept
    async with httpx.AsyncClient(
        timeout=TIMEOUT_S,
        follow_redirects=False,
        max_redirects=0,
    ) as client:
        # Manual redirect following only within allowlist.
        current = url
        for _ in range(3):
            resp = await client.get(current, headers=headers)
            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("location")
                if not loc:
                    raise GameImportError("network", "Redirect without Location header.")
                nxt = urlparse(loc if loc.startswith("http") else f"https://{urlparse(current).hostname}{loc}")
                if (nxt.hostname or "").lower() not in ALLOWED_HOSTS or nxt.scheme != "https":
                    raise GameImportError("network", "Redirect left the allowlisted hosts.")
                current = nxt.geturl()
                continue
            content = resp.content
            if len(content) > MAX_BYTES:
                raise GameImportError("too_large", "Provider response exceeds size limit.")
            return resp
        raise GameImportError("network", "Too many redirects.")


async def fetch_lichess_pgn(game_id: str) -> str:
    url = f"https://lichess.org/game/export/{game_id}?moves=true&tags=true&clocks=false&evals=false&opening=true"
    resp = await _get(url, accept="application/x-chess-pgn")
    if resp.status_code == 404:
        raise GameImportError("not_found", "Lichess game not found or inaccessible.")
    if resp.status_code == 429:
        raise GameImportError("rate_limited", "Lichess rate-limited the request. Try again shortly.")
    if resp.status_code >= 400:
        raise GameImportError("provider_error", f"Lichess returned HTTP {resp.status_code}.")
    text = resp.text.strip()
    if not text or "[" not in text:
        raise GameImportError("invalid_pgn", "Lichess response did not contain a PGN.")
    return text


async def fetch_chesscom_pgn(kind: str, game_id: str) -> str:
    """Resolve via public callback + monthly Published-Data archive (no private APIs)."""
    cb = await _get(f"https://www.chess.com/callback/{kind}/game/{game_id}", accept="application/json")
    if cb.status_code == 404:
        raise GameImportError("not_found", "Chess.com game not found or inaccessible.")
    if cb.status_code == 429:
        raise GameImportError("rate_limited", "Chess.com rate-limited the request. Try again shortly.")
    if cb.status_code >= 400:
        raise GameImportError("provider_error", f"Chess.com callback returned HTTP {cb.status_code}.")
    try:
        data = cb.json()
    except Exception as exc:
        raise GameImportError("invalid_pgn", "Chess.com callback returned invalid JSON.") from exc
    game = data.get("game") if isinstance(data, dict) else None
    if not isinstance(game, dict):
        raise GameImportError("not_found", "Chess.com did not return game data for that URL.")
    headers = game.get("pgnHeaders") or {}
    white = (headers.get("White") or "").strip().lower()
    date = (headers.get("Date") or "").strip()  # YYYY.MM.DD
    parts = date.split(".")
    if not white or len(parts) < 2:
        raise GameImportError(
            "unsupported",
            "Could not resolve Chess.com archive coordinates from that game. Paste the PGN instead.",
        )
    year, month = parts[0], parts[1].zfill(2)
    arch = await _get(
        f"https://api.chess.com/pub/player/{white}/games/{year}/{month}",
        accept="application/json",
    )
    if arch.status_code == 404:
        raise GameImportError("not_found", "Chess.com monthly archive not found for that player/date.")
    if arch.status_code == 429:
        raise GameImportError("rate_limited", "Chess.com rate-limited the archive request.")
    if arch.status_code >= 400:
        raise GameImportError("provider_error", f"Chess.com archive returned HTTP {arch.status_code}.")
    try:
        body = arch.json()
    except Exception as exc:
        raise GameImportError("invalid_pgn", "Chess.com archive returned invalid JSON.") from exc
    games = body.get("games") if isinstance(body, dict) else None
    if not isinstance(games, list):
        raise GameImportError("not_found", "Chess.com archive contained no games.")
    needle = str(game_id)
    for g in games:
        if not isinstance(g, dict):
            continue
        url = str(g.get("url") or "")
        if url.rstrip("/").endswith(needle):
            pgn = g.get("pgn")
            if isinstance(pgn, str) and pgn.strip():
                return pgn.strip()
    raise GameImportError(
        "not_found",
        "Game id was not present in the player's public monthly archive (private, deleted, or unfinished).",
    )


async def import_game_url(url: str) -> dict[str, Any]:
    parsed = _validate_url(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or "/"

    if "lichess.org" in host:
        m = _LICHESS_PATH.match(path)
        if not m:
            # Accept bare /abcdefgh or /abcdefgh/black
            m2 = re.match(r"^/([a-zA-Z0-9]{8})(?:/|$)", path)
            if not m2:
                raise GameImportError("invalid_url", "Could not parse a Lichess game id from that URL.")
            game_id = m2.group(1)
        else:
            game_id = m.group(1)
        pgn = await fetch_lichess_pgn(game_id)
        return {"provider": "lichess", "game_id": game_id, "pgn": pgn, "source_url": url}

    if "chess.com" in host:
        m = _CHESSCOM_PATH.match(path)
        if not m:
            raise GameImportError(
                "invalid_url",
                "Expected a Chess.com URL like https://www.chess.com/game/live/<id>.",
            )
        kind, game_id = m.group(1), m.group(2)
        pgn = await fetch_chesscom_pgn(kind, game_id)
        return {"provider": "chesscom", "game_id": game_id, "pgn": pgn, "source_url": url}

    raise GameImportError("unsupported_provider", "Unsupported game provider.")

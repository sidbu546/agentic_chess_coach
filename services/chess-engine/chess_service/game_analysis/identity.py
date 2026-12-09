"""Stable identities for games, revisions, configs and jobs."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def digest(*parts: Any, n: int = 16) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(_canon(part).encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:n]


def game_id_for(*, start_fen: str, mainline_uci: Sequence[str], headers: Mapping[str, str] | None = None) -> str:
    """Content identity for a game. Not start-FEN alone.

    Two independent games from the standard start stay distinct when their
    mainlines differ. Headers are included so identical move lists with
    different Event/Date tags remain distinguishable when provided.
    """
    hdr = {k: headers[k] for k in sorted(headers or {}) if k not in ("",)}
    return digest("game", start_fen, list(mainline_uci), hdr)


def revision_id_for(*, game_id: str, mainline_uci: Sequence[str], branch_id: str = "mainline") -> str:
    """Revision of a selected analysis branch within a game."""
    return digest("revision", game_id, branch_id, list(mainline_uci))


def config_id_for(config: Mapping[str, Any]) -> str:
    return digest("config", dict(config))


def job_id_new() -> str:
    return digest("job", hashlib.sha256(str(__import__("time").time_ns()).encode()).hexdigest(), n=12)


def position_key(*, start_fen: str, moves: Sequence[str]) -> str:
    """Full history position key (not the engine analysis window)."""
    return digest("position", start_fen, list(moves), n=20)

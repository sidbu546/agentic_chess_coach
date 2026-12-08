"""Lightweight opening-name surface from the Phase 7 catalog (no hardcoded Vienna list)."""
from __future__ import annotations

import re
import threading
from functools import lru_cache
from typing import Iterable


_LOCK = threading.Lock()
_TOKENS: frozenset[str] | None = None
_PHRASES: tuple[str, ...] | None = None


def _load_catalog_names() -> tuple[frozenset[str], tuple[str, ...]]:
    """Best-effort import of chess-engine opening graph names."""
    try:
        import sys
        from pathlib import Path

        engine_root = Path(__file__).resolve().parents[2] / "chess-engine"
        if str(engine_root) not in sys.path:
            sys.path.insert(0, str(engine_root))
        from chess_service.openings.graph import get_graph

        graph = get_graph()
        phrases: set[str] = set()
        tokens: set[str] = set()
        for entry in graph.entries.values():
            name = (entry.name or "").strip()
            if not name:
                continue
            phrases.add(name.casefold())
            # Significant tokens from the name (skip tiny words)
            for tok in re.findall(r"[A-Za-z][A-Za-z']{2,}", name):
                t = tok.casefold()
                if t in {"the", "with", "and", "for", "from", "variation", "defense", "defence", "game", "opening", "attack", "system", "accepted", "declined"}:
                    continue
                tokens.add(t)
            # Family-ish prefixes before colon / comma
            head = re.split(r"[:,]", name, maxsplit=1)[0].strip().casefold()
            if len(head) >= 4:
                phrases.add(head)
        return frozenset(tokens), tuple(sorted(phrases, key=len, reverse=True)[:8000])
    except Exception:
        return frozenset(), tuple()


def catalog_tokens() -> frozenset[str]:
    global _TOKENS, _PHRASES
    with _LOCK:
        if _TOKENS is None:
            _TOKENS, _PHRASES = _load_catalog_names()
        return _TOKENS


def catalog_phrases() -> tuple[str, ...]:
    global _TOKENS, _PHRASES
    with _LOCK:
        if _PHRASES is None:
            _TOKENS, _PHRASES = _load_catalog_names()
        return _PHRASES


_STOP_TOKENS = frozenset(
    {
        "trap",
        "traps",
        "mate",
        "check",
        "move",
        "moves",
        "line",
        "lines",
        "idea",
        "ideas",
        "plan",
        "plans",
        "pawn",
        "pawns",
        "piece",
        "king",
        "queen",
        "rook",
        "bishop",
        "knight",
        "white",
        "black",
        "another",
        "instead",
        "after",
        "before",
        "accepted",
        "declined",
        "gambit",  # too generic alone; phrases still match
        "opening",
        "variation",
        "defense",
        "defence",
        "attack",
        "system",
        "game",
    }
)


def question_mentions_catalog_opening(question: str) -> str | None:
    """Return a catalog phrase/token match suitable as opening_query, or None."""
    q = (question or "").strip()
    if not q:
        return None
    q_cf = q.casefold()
    # Prefer longer phrase matches (skip ultra-generic single words)
    for phrase in catalog_phrases()[:4000]:
        if len(phrase) < 6:
            continue
        if phrase in _STOP_TOKENS:
            continue
        if phrase in q_cf:
            return phrase
    # Token hit — return the token for resolve_opening_name
    for tok in re.findall(r"[A-Za-z][A-Za-z']{3,}", q):
        t = tok.casefold()
        if t in _STOP_TOKENS:
            continue
        if t in catalog_tokens():
            return tok
    return None


@lru_cache(maxsize=1)
def catalog_loaded() -> bool:
    return bool(catalog_tokens())


@lru_cache(maxsize=4096)
def catalog_entry_ply(entry_id: str) -> int | None:
    """Return defining SAN length for a catalog entry id, if importable."""
    try:
        import sys
        from pathlib import Path

        engine_root = Path(__file__).resolve().parents[2] / "chess-engine"
        if str(engine_root) not in sys.path:
            sys.path.insert(0, str(engine_root))
        from chess_service.openings.graph import get_graph

        entry = get_graph().get_entry(entry_id)
        if entry is None:
            return None
        sans = getattr(entry, "sans", None) or ()
        return len(sans) if sans else None
    except Exception:
        return None

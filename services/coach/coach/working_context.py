"""Phase 8E: bounded conversational working context (per session/game).

Not long-term Player Model memory — short-lived topic/branch references for follow-ups
like "another", "instead", "that variation", "go back".
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WorkingContext:
    topic: str | None = None  # e.g. opening family / motif / technique
    opening_query: str | None = None
    motif: str | None = None
    technique_id: str | None = None
    branch_ply: int | None = None  # suggested historical ply (e.g. after acceptance)
    branch_description: str | None = None
    last_variation_summary: str | None = None
    investigated_ids: list[str] = field(default_factory=list)  # prior request position ids (descriptive)
    unresolved: str | None = None
    game_key: str | None = None  # start_fen|move_count fingerprint
    updated_at: float = field(default_factory=time.time)

    def prompt_block(self) -> str:
        bits: list[str] = []
        if self.topic:
            bits.append(f"topic: {self.topic}")
        if self.opening_query:
            bits.append(f"opening under discussion: {self.opening_query}")
        if self.motif:
            bits.append(f"motif: {self.motif}")
        if self.technique_id:
            bits.append(f"technique: {self.technique_id}")
        if self.branch_ply is not None:
            bits.append(f"relevant branch ply: {self.branch_ply}" + (f" ({self.branch_description})" if self.branch_description else ""))
        if self.last_variation_summary:
            bits.append(f"last discussed variation: {self.last_variation_summary[:240]}")
        if self.unresolved:
            bits.append(f"unresolved: {self.unresolved[:200]}")
        if not bits:
            return ""
        return (
            "Conversational working context (follow-ups like 'another', 'instead', 'go back' may use this; "
            "a clearly position-local question about the displayed board still uses the displayed board):\n"
            + "\n".join(f"- {b}" for b in bits)
        )

    def to_wire(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "opening_query": self.opening_query,
            "motif": self.motif,
            "technique_id": self.technique_id,
            "branch_ply": self.branch_ply,
            "branch_description": self.branch_description,
            "last_variation_summary": self.last_variation_summary,
            "investigated_ids": list(self.investigated_ids)[-8:],
            "unresolved": self.unresolved,
            "game_key": self.game_key,
        }


class WorkingContextStore:
    """In-process session store; bounded and isolated by (player_id, session_id, game_key)."""

    def __init__(self, *, max_entries: int = 256, ttl_s: float = 6 * 3600):
        self._lock = threading.Lock()
        self._data: dict[str, WorkingContext] = {}
        self.max_entries = max_entries
        self.ttl_s = ttl_s

    @staticmethod
    def key(player_id: str, session_id: str | None, game_key: str | None) -> str:
        return f"{player_id}|{session_id or 'default'}|{game_key or 'any'}"

    def get(self, player_id: str, session_id: str | None, game_key: str | None) -> WorkingContext:
        k = self.key(player_id, session_id, game_key)
        with self._lock:
            self._purge()
            ctx = self._data.get(k)
            if ctx is None:
                ctx = WorkingContext(game_key=game_key)
                self._data[k] = ctx
            return ctx

    def save(self, player_id: str, session_id: str | None, game_key: str | None, ctx: WorkingContext) -> None:
        k = self.key(player_id, session_id, game_key)
        ctx.updated_at = time.time()
        ctx.game_key = game_key
        with self._lock:
            self._purge()
            self._data[k] = ctx
            if len(self._data) > self.max_entries:
                # drop oldest
                oldest = sorted(self._data.items(), key=lambda kv: kv[1].updated_at)[: len(self._data) - self.max_entries]
                for ok, _ in oldest:
                    self._data.pop(ok, None)

    def _purge(self) -> None:
        now = time.time()
        dead = [k for k, v in self._data.items() if now - v.updated_at > self.ttl_s]
        for k in dead:
            self._data.pop(k, None)


# Process-wide store used by CoachAgent.
WORKING_CONTEXT = WorkingContextStore()


def game_key_for(position: dict[str, Any]) -> str:
    start = position.get("start_fen") or ""
    n = len(position.get("moves") or [])
    return f"{start}|{n}"

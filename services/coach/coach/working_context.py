"""Phase 8E: bounded conversational working context (per session/game).

Not long-term Player Model memory — short-lived topic/branch references for follow-ups
like "another", "instead", "that variation", "go back".
Phase 9.0: also holds stable playable variation references from verified lines.
"""
from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass, field
from typing import Any


def variation_id_for(start_fen: str, ucis: list[str]) -> str:
    """Stable id for a playable line (start FEN + UCI sequence)."""
    raw = f"{start_fen}|{' '.join(ucis)}"
    return "var_" + hashlib.sha1(raw.encode()).hexdigest()[:12]


@dataclass
class PlayableVariation:
    """A verified line the player can later ask to show on the board."""

    variation_id: str
    title: str
    label: str
    start_fen: str
    steps: list[dict[str, Any]]
    provenance: str = "hypothetical"  # actual | hypothetical
    game_key: str | None = None
    session_id: str | None = None
    created_at: float = field(default_factory=time.time)

    def to_wire(self) -> dict[str, Any]:
        return {
            "variation_id": self.variation_id,
            "title": self.title,
            "label": self.label,
            "start_fen": self.start_fen,
            "steps": list(self.steps),
            "provenance": self.provenance,
            "game_key": self.game_key,
            "session_id": self.session_id,
        }

    @classmethod
    def from_line(
        cls,
        line: Any,
        *,
        game_key: str | None,
        session_id: str | None,
        provenance: str = "hypothetical",
        ordinal: int = 1,
    ) -> PlayableVariation:
        steps = []
        for s in getattr(line, "steps", None) or []:
            if hasattr(s, "model_dump"):
                steps.append(s.model_dump())
            elif isinstance(s, dict):
                steps.append(s)
        ucis = [str(s.get("uci") or "") for s in steps]
        sans = [str(s.get("san") or "") for s in steps if s.get("san")]
        start_fen = getattr(line, "start_fen", "") or ""
        title = (getattr(line, "title", None) or "").strip()
        label = title or (" ".join(sans[:8]) if sans else f"variation {ordinal}")
        return cls(
            variation_id=variation_id_for(start_fen, ucis),
            title=title or label,
            label=label,
            start_fen=start_fen,
            steps=steps,
            provenance=provenance,
            game_key=game_key,
            session_id=session_id,
        )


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
    # Phase 9.0: stable playable variations (newest last); capped.
    playable_variations: list[PlayableVariation] = field(default_factory=list)
    last_shown_variation_id: str | None = None
    updated_at: float = field(default_factory=time.time)

    def register_lines(
        self,
        lines: list[Any],
        *,
        game_key: str | None,
        session_id: str | None,
        provenance: str = "hypothetical",
        max_keep: int = 12,
    ) -> list[PlayableVariation]:
        """Upsert verified lines; return the registered refs in answer order."""
        registered: list[PlayableVariation] = []
        for i, line in enumerate(lines or [], start=1):
            if not getattr(line, "steps", None):
                continue
            ref = PlayableVariation.from_line(
                line, game_key=game_key, session_id=session_id, provenance=provenance, ordinal=i
            )
            self.playable_variations = [v for v in self.playable_variations if v.variation_id != ref.variation_id]
            self.playable_variations.append(ref)
            registered.append(ref)
        if len(self.playable_variations) > max_keep:
            self.playable_variations = self.playable_variations[-max_keep:]
        return registered

    def find_variation(self, variation_id: str) -> PlayableVariation | None:
        for v in reversed(self.playable_variations):
            if v.variation_id == variation_id:
                return v
        return None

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
        if self.playable_variations:
            recent = self.playable_variations[-5:]
            listed = "; ".join(f"{i}. [{v.variation_id}] {v.label}" for i, v in enumerate(recent, start=1))
            bits.append(f"playable variations the player can ask to show: {listed}")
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
            "playable_variations": [v.to_wire() for v in self.playable_variations[-8:]],
            "last_shown_variation_id": self.last_shown_variation_id,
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


def game_key_for(position: dict[str, Any], workspace: Any | None = None) -> str:
    """Stable game association for working context.

    Ply changes during navigation must not isolate follow-ups like
    "show that variation" from earlier answers in the same imported game.

    Start FEN alone is not enough: two independent games from the standard
    start would collide. Prefer workspace.game_version (revision within the
    page session) when present so imports/resets isolate conversational state
    without tying the key to the selected node.
    """
    start = str(position.get("start_fen") or "")
    gv = None
    if workspace is not None:
        gv = getattr(workspace, "game_version", None)
        if gv is None and isinstance(workspace, dict):
            gv = workspace.get("game_version")
    if gv is not None:
        return f"{start}|gv{int(gv)}"
    return start

"""Phase 8E: registered investigation positions (multi-root scope).

Position ids are registry handles validated against real PositionRefs — never free-form
LLM inventions without registration.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

OriginType = Literal[
    "displayed",
    "historical_game",
    "alternative_branch",
    "opening_reference",
    "endgame_reference",
    "hypothetical",
    "line_result",
]

DISPLAYED_ID = "displayed"


@dataclass
class RegisteredPosition:
    id: str
    position: dict[str, Any]  # PositionRef wire: start_fen + moves (UCI)
    fen: str
    origin: OriginType
    description: str = ""
    parent_id: str | None = None
    game_ply: int | None = None  # len(moves) from start_fen
    opening_ref: str | None = None
    endgame_ref: str | None = None
    continuation_sans: list[str] = field(default_factory=list)  # from parent, if any
    history_complete: bool = True
    provenance: str = ""

    def wire(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "fen": self.fen,
            "origin": self.origin,
            "description": self.description,
            "parent_id": self.parent_id,
            "game_ply": self.game_ply,
            "opening_ref": self.opening_ref,
            "endgame_ref": self.endgame_ref,
            "continuation_sans": list(self.continuation_sans),
            "history_complete": self.history_complete,
            "provenance": self.provenance,
            "position": {
                "start_fen": self.position.get("start_fen"),
                "move_count": len(self.position.get("moves") or []),
            },
        }


class PositionRegistry:
    """Bounded per-request registry of validated investigation positions."""

    def __init__(self, *, max_positions: int = 24):
        self.max_positions = max_positions
        self._by_id: dict[str, RegisteredPosition] = {}
        self.active_id: str = DISPLAYED_ID
        self._seq = 0

    def get(self, position_id: str | None) -> RegisteredPosition | None:
        if position_id is None or position_id == "" or position_id == "active":
            return self._by_id.get(self.active_id)
        return self._by_id.get(position_id)

    def require(self, position_id: str | None) -> RegisteredPosition:
        pos = self.get(position_id)
        if pos is None:
            raise KeyError(f"unknown investigation position id: {position_id!r}")
        return pos

    def register(self, rec: RegisteredPosition) -> RegisteredPosition:
        if len(self._by_id) >= self.max_positions and rec.id not in self._by_id:
            raise RuntimeError(f"investigation position registry full (max {self.max_positions})")
        self._by_id[rec.id] = rec
        return rec

    def register_displayed(self, position: dict[str, Any], fen: str) -> RegisteredPosition:
        start = position.get("start_fen") or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        moves = list(position.get("moves") or [])
        return self.register(
            RegisteredPosition(
                id=DISPLAYED_ID,
                position={"start_fen": start, "moves": moves},
                fen=fen,
                origin="displayed",
                description="Displayed board (UI)",
                game_ply=len(moves),
                history_complete=True,
                provenance="request.position",
            )
        )

    def new_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}_{self._seq}"

    def set_active(self, position_id: str) -> RegisteredPosition:
        if position_id not in self._by_id:
            raise KeyError(f"unknown investigation position id: {position_id!r}")
        self.active_id = position_id
        return self._by_id[position_id]

    def list(self) -> list[dict[str, Any]]:
        return [p.wire() for p in self._by_id.values()]

    def historical_id(self, ply: int) -> str:
        return f"hist_ply_{ply}"

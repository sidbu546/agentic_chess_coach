"""Attacking/defending side roles for technique geometry (color-invariant)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import chess

from .signatures import MaterialSignature, material_signature


@dataclass(frozen=True)
class EndgameRoles:
    """Who is trying to convert vs hold. Mechanical heuristic — not outcome."""

    attacker: chess.Color | None  # None if equal material
    defender: chess.Color | None
    attacker_label: str  # white|black|none
    defender_label: str
    side_to_move_is_attacker: bool | None
    signature: MaterialSignature

    def to_wire(self) -> dict[str, Any]:
        return {
            "attacker": self.attacker_label,
            "defender": self.defender_label,
            "side_to_move_is_attacker": self.side_to_move_is_attacker,
            "signature": self.signature.to_wire(),
        }


def assign_roles(board: chess.Board, signature: MaterialSignature | None = None) -> EndgameRoles:
    sig = signature or material_signature(board)
    if sig.attacker_color == "equal":
        return EndgameRoles(
            attacker=None,
            defender=None,
            attacker_label="none",
            defender_label="none",
            side_to_move_is_attacker=None,
            signature=sig,
        )
    attacker = chess.WHITE if sig.attacker_color == "white" else chess.BLACK
    defender = not attacker
    return EndgameRoles(
        attacker=attacker,
        defender=defender,
        attacker_label=sig.attacker_color,
        defender_label="black" if attacker == chess.WHITE else "white",
        side_to_move_is_attacker=(board.turn == attacker),
        signature=sig,
    )

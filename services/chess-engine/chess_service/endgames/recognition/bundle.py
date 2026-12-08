"""Aggregate recognition bundle for endgame_context."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import chess

from .geometry import (
    connected_passed_pawns,
    opposition_geometry,
    passed_pawns,
    wrong_bishop_rook_pawn_geometry,
)
from .patterns import PatternMatch, recognize_patterns
from .roles import EndgameRoles, assign_roles
from .signatures import MaterialSignature, material_signature


@dataclass
class RecognitionBundle:
    signature: MaterialSignature
    roles: EndgameRoles
    patterns: list[PatternMatch]
    opposition: dict[str, Any]
    passed_pawns_attacker: list[str]
    connected_passed_attacker: list[list[str]]
    wrong_bishop: dict[str, Any] | None
    limitations: list[str] = field(default_factory=list)

    def to_wire(self) -> dict[str, Any]:
        return {
            "signature": self.signature.to_wire(),
            "roles": self.roles.to_wire(),
            "patterns": [p.to_wire() for p in self.patterns],
            "opposition": self.opposition,
            "passed_pawns_attacker": self.passed_pawns_attacker,
            "connected_passed_attacker": self.connected_passed_attacker,
            "wrong_bishop": self.wrong_bishop,
            "limitations": self.limitations,
            "notes": (
                "Recognition is geometric/material only. It does not establish "
                "theoretical outcomes or technique success against best defense."
            ),
        }


def recognize_endgame(board: chess.Board) -> RecognitionBundle:
    sig = material_signature(board)
    roles = assign_roles(board, sig)
    patterns = recognize_patterns(board)
    opp = opposition_geometry(board).to_wire()
    pps: list[str] = []
    conn: list[list[str]] = []
    if roles.attacker is not None:
        pps = [chess.square_name(s) for s in passed_pawns(board, roles.attacker)]
        conn = [
            [chess.square_name(a), chess.square_name(b)]
            for a, b in connected_passed_pawns(board, roles.attacker)
        ]
    wb = wrong_bishop_rook_pawn_geometry(board)
    limitations = [
        "Recognition alone does not imply a theoretical win/draw/loss.",
        "Approximate pattern matches must not be treated as exact named-position claims.",
        "Tablebase outcomes are separate from named pattern claims.",
    ]
    if sig.piece_count > 7:
        limitations.append("Busy middlegame material — endgame recognizers may be non-applicable.")
    return RecognitionBundle(
        signature=sig,
        roles=roles,
        patterns=patterns,
        opposition=opp,
        passed_pawns_attacker=pps,
        connected_passed_attacker=conn,
        wrong_bishop=wb,
        limitations=limitations,
    )

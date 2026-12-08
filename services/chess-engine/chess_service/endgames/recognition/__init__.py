"""Deterministic endgame recognition (Phase 8B). Geometric/material only — not outcomes."""
from __future__ import annotations

from .signatures import material_signature, MaterialSignature
from .roles import assign_roles, EndgameRoles
from .geometry import (
    king_distance,
    opposition_geometry,
    square_rule,
    key_squares_kp,
    pawn_promotion_square,
    bishop_controls_square,
)
from .patterns import recognize_patterns, PatternMatch
from .bundle import recognize_endgame, RecognitionBundle

__all__ = [
    "material_signature",
    "MaterialSignature",
    "assign_roles",
    "EndgameRoles",
    "king_distance",
    "opposition_geometry",
    "square_rule",
    "key_squares_kp",
    "pawn_promotion_square",
    "bishop_controls_square",
    "recognize_patterns",
    "PatternMatch",
    "recognize_endgame",
    "RecognitionBundle",
]

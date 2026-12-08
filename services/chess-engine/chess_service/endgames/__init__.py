"""Endgame evidence (8A) and conceptual/technique intelligence (8B)."""
from __future__ import annotations

from .conceptual_context import build_endgame_context
from .context_service import build_endgame_context_response
from .service import build_tablebase_probe_response, get_tablebase_settings, probe_position_outcome

__all__ = [
    "build_tablebase_probe_response",
    "build_endgame_context",
    "build_endgame_context_response",
    "get_tablebase_settings",
    "probe_position_outcome",
]
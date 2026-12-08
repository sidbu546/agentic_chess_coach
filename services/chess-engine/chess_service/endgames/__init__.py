"""Phase 8A endgame evidence: optional tablebase probing (no Stockfish, no LLM)."""
from __future__ import annotations

from .service import build_tablebase_probe_response, get_tablebase_settings

__all__ = ["build_tablebase_probe_response", "get_tablebase_settings"]

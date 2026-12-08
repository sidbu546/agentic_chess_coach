"""Filesystem locations for the pinned opening catalog."""
from __future__ import annotations

from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = ENGINE_ROOT / "data" / "openings"
LICHESS_DIR = DATA_ROOT / "lichess_chess_openings"
PIN_PATH = LICHESS_DIR / "PIN.json"
TSV_NAMES = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")
BUILT_DIR = DATA_ROOT / "built"

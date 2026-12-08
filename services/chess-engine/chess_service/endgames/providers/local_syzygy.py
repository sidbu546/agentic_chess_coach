"""Optional local Syzygy probing via python-chess."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import chess

from ..cache import GLOBAL_TB_CACHE
from ..types import RawOutcome
from .base import ProviderProbeResult

# Lazily opened tablebase handle (process-wide).
_TB: Any = None
_TB_PATH: str | None = None
_TB_ERROR: str | None = None


def _cache_key(board: chess.Board, path: str) -> str:
    # Syzygy WDL/DTZ for a position with fresh-counter semantics: EP + turn + pieces matter;
    # halfmove/fullmove do not change raw WDL/DTZ table lookup for the same board state.
    fen_core = " ".join(board.fen().split(" ")[:4])
    return f"local_syzygy|{path}|{fen_core}|pc={len(board.piece_map())}"


def close_tablebase() -> None:
    global _TB, _TB_PATH, _TB_ERROR
    if _TB is not None:
        try:
            _TB.close()
        except Exception:  # noqa: BLE001
            pass
    _TB = None
    _TB_PATH = None
    _TB_ERROR = None


def _open(path: str):
    global _TB, _TB_PATH, _TB_ERROR
    if _TB is not None and _TB_PATH == path:
        return _TB
    close_tablebase()
    import chess.syzygy

    try:
        _TB = chess.syzygy.open_tablebase(path, load_wdl=True, load_dtz=True)
        _TB_PATH = path
        _TB_ERROR = None
        return _TB
    except Exception as exc:  # noqa: BLE001
        _TB_ERROR = str(exc)
        _TB = None
        _TB_PATH = None
        raise


class LocalSyzygyProvider:
    name = "local_syzygy"

    def __init__(self, path: str | None, *, piece_limit: int = 5):
        self.path = (path or "").strip() or None
        self.piece_limit = piece_limit

    def configured(self) -> bool:
        if not self.path:
            return False
        p = Path(self.path)
        return p.is_dir()

    def probe(self, board: chess.Board) -> ProviderProbeResult:
        if not self.configured():
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="not_configured",
                failure="syzygy_path_unset_or_missing",
                limitations=["Local Syzygy path not configured or directory missing."],
            )
        assert self.path is not None
        if len(board.piece_map()) > self.piece_limit:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="above_local_piece_limit",
                limitations=[f"Local provider limited to {self.piece_limit} pieces."],
            )
        if board.castling_rights:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="ineligible",
                failure="castling_rights",
                limitations=["Syzygy does not include positions with castling rights."],
            )

        key = _cache_key(board, self.path)
        cached = GLOBAL_TB_CACHE.get(key)
        if cached is not None:
            raw = RawOutcome(**cached["raw"])
            return ProviderProbeResult(
                ok=bool(cached.get("ok")),
                provider=self.name,
                raw=raw,
                coverage=cached.get("coverage", "unknown"),
                failure=cached.get("failure"),
                limitations=list(cached.get("limitations") or []),
                latency_ms=0.0,
                cache_hit=True,
                provenance={"cache_key": key, "source": "memory_cache"},
            )

        t0 = time.perf_counter()
        try:
            tb = _open(self.path)
        except Exception as exc:  # noqa: BLE001
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="not_configured",
                failure="open_failed",
                limitations=[f"Failed to open Syzygy tables: {exc}"],
            )

        limitations = [
            "Local Syzygy WDL assumes a fresh halfmove counter (provider convention).",
            "DTZ is distance to zeroing under DTZ50'', not distance to mate.",
            "Do not invent current-clock outcomes from rounded DTZ alone.",
        ]
        try:
            wdl = tb.probe_wdl(board)
            dtz = None
            dtz_rounded = None
            try:
                dtz = tb.probe_dtz(board)
                # python-chess documents possible off-by-one rounding.
                dtz_rounded = True
            except KeyError:
                limitations.append("DTZ tables missing or incomplete for this material (WDL may still be present).")
            raw = RawOutcome(wdl=int(wdl), dtz=dtz, dtz_rounded=dtz_rounded, category=None)
            coverage = "full" if dtz is not None else "partial"
            result = ProviderProbeResult(
                ok=True,
                provider=self.name,
                raw=raw,
                coverage=coverage,
                limitations=limitations,
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
                provenance={"path": self.path, "material_hint": True},
            )
            GLOBAL_TB_CACHE.put(
                key,
                {
                    "ok": True,
                    "raw": raw.to_wire(),
                    "coverage": coverage,
                    "failure": None,
                    "limitations": limitations,
                },
            )
            return result
        except KeyError as exc:
            result = ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="missing_tables",
                failure="missing_tables",
                limitations=limitations
                + [
                    "Required WDL/DTZ files missing for this material or a capture/promotion dependency.",
                    str(exc),
                ],
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            )
            GLOBAL_TB_CACHE.put(
                key,
                {
                    "ok": False,
                    "raw": RawOutcome().to_wire(),
                    "coverage": "missing_tables",
                    "failure": "missing_tables",
                    "limitations": result.limitations,
                },
            )
            return result
        except Exception as exc:  # noqa: BLE001
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="probe_error",
                limitations=limitations + [f"Local probe error: {exc}"],
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            )

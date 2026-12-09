"""Dedicated interactive Stockfish process for continuous UI analysis.

Isolated from the FIFO EnginePool used by coach skills and /v1/analyze.
One long-lived UCI process streams MultiPV updates; position changes stop the
current search and start a new one without quitting the process (TT retained
within a game session unless reset).
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import chess
import chess.engine

from .types import EngineId, EngineUnavailable
from .worker import _parse_engine_id, _score_parts

log = logging.getLogger("chess_service.engine.interactive")

InfoCallback = Callable[[dict[str, Any]], None]


@dataclass
class InteractiveSnapshot:
    generation: int
    depth: int
    seldepth: int
    nodes: int
    nps: int
    time_ms: int
    multipv: int
    infos: list[dict]  # raw multipv info dicts from python-chess
    engine: EngineId


class InteractiveEngine:
    """Single-process interactive analyser. Thread-safe for start/stop/shutdown."""

    def __init__(
        self,
        path: str | list[str],
        *,
        threads: int = 1,
        hash_mb: int = 64,
    ):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self._lock = threading.RLock()
        self._engine: chess.engine.SimpleEngine | None = None
        self._id: EngineId | None = None
        self._generation = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._game_token = object()  # shared within a session for TT reuse
        self._degraded = True

    @property
    def engine_id(self) -> EngineId | None:
        return self._id

    @property
    def degraded(self) -> bool:
        return self._degraded or self._id is None

    def start(self) -> EngineId:
        with self._lock:
            if self._engine is not None and self._id is not None:
                return self._id
            try:
                engine = chess.engine.SimpleEngine.popen_uci(self.path)
                engine.configure({"Threads": self.threads, "Hash": self.hash_mb})
            except Exception as exc:
                self._engine = None
                self._id = None
                self._degraded = True
                raise EngineUnavailable(f"Could not start interactive Stockfish: {exc}") from exc
            self._engine = engine
            self._id = _parse_engine_id(engine.id.get("name", "Stockfish"))
            self._degraded = False
            log.info(
                "interactive_engine_started name=%s version=%s threads=%s hash=%s",
                self._id.name, self._id.version, self.threads, self.hash_mb,
            )
            return self._id

    def shutdown(self) -> None:
        with self._lock:
            self._stop_search_unlocked()
            engine = self._engine
            self._engine = None
            self._id = None
            self._degraded = True
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    try:
                        engine.close()
                    except Exception:
                        pass
            log.info("interactive_engine_shutdown")

    def reset_game(self) -> None:
        """Force ucinewgame on the next search (new imported game / incompatible state)."""
        with self._lock:
            self._game_token = object()

    def stop_search(self) -> int:
        """Stop the current search; returns the generation that was stopped."""
        with self._lock:
            gen = self._generation
            self._stop_search_unlocked()
            return gen

    def _stop_search_unlocked(self) -> None:
        self._stop.set()
        thread = self._thread
        # python-chess analysis responds to stop via the context manager / engine.stop
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._thread = None

    def stream(
        self,
        board: chess.Board,
        *,
        multipv: int = 3,
        max_depth: int = 40,
        on_update: InfoCallback | None = None,
    ) -> Iterator[InteractiveSnapshot]:
        """Stop any prior search and stream MultiPV snapshots for `board`.

        Yields whenever a full MultiPV set at a new depth is available (and
        periodically for the same depth as nodes grow). Stops when stop_search()
        is called, max_depth is reached, or the engine errors.
        """
        with self._lock:
            if self._engine is None or self._id is None:
                self.start()
            assert self._engine is not None and self._id is not None
            self._stop_search_unlocked()
            self._generation += 1
            generation = self._generation
            self._stop.clear()
            engine = self._engine
            engine_id = self._id
            game = self._game_token
            multipv = max(1, min(5, int(multipv)))
            max_depth = max(1, min(99, int(max_depth)))

        out_q: list[InteractiveSnapshot] = []
        q_lock = threading.Lock()
        done = threading.Event()
        error_box: dict[str, BaseException] = {}

        def run() -> None:
            try:
                # Depth 99 → unbounded search until stop (interactive analysis).
                limit = chess.engine.Limit() if max_depth >= 99 else chess.engine.Limit(depth=max_depth)
                started = time.monotonic()
                last_emitted_depth = -1
                last_emit_nodes = 0
                # Keep one slot per multipv rank (1-indexed).
                slots: dict[int, dict] = {}
                with engine.analysis(board, limit, multipv=multipv, game=game) as analysis:
                    for info in analysis:
                        if self._stop.is_set() or generation != self._generation:
                            analysis.stop()
                            break
                        rank = int(info.get("multipv") or 1)
                        if info.get("pv"):
                            slots[rank] = dict(info)
                        # Emit when we have a complete MultiPV set for the current depth of PV1.
                        pv1 = slots.get(1)
                        if not pv1:
                            continue
                        depth = int(pv1.get("depth") or 0)
                        nodes = int(pv1.get("nodes") or 0)
                        if not all(
                            r in slots and int(slots[r].get("depth") or 0) >= depth
                            for r in range(1, multipv + 1)
                        ):
                            continue
                        # Emit on depth increase, or every ~250k nodes at same depth.
                        if depth <= last_emitted_depth and nodes - last_emit_nodes < 250_000:
                            continue
                        ordered = [slots[r] for r in range(1, multipv + 1)]
                        snap = InteractiveSnapshot(
                            generation=generation,
                            depth=depth,
                            seldepth=int(pv1.get("seldepth") or depth),
                            nodes=nodes,
                            nps=int(pv1.get("nps") or 0),
                            time_ms=int((time.monotonic() - started) * 1000),
                            multipv=multipv,
                            infos=ordered,
                            engine=engine_id,
                        )
                        last_emitted_depth = depth
                        last_emit_nodes = nodes
                        with q_lock:
                            out_q.append(snap)
                        if on_update:
                            on_update({"generation": generation, "depth": depth, "nodes": nodes})
                        if depth >= max_depth:
                            break
            except Exception as exc:
                error_box["error"] = exc
                log.exception("interactive_search_failed generation=%s", generation)
            finally:
                done.set()

        thread = threading.Thread(target=run, name=f"sf-interactive-{generation}", daemon=True)
        with self._lock:
            self._thread = thread
        thread.start()

        try:
            while True:
                snap = None
                with q_lock:
                    if out_q:
                        snap = out_q.pop(0)
                if snap is not None:
                    if snap.generation != self._generation:
                        continue
                    yield snap
                    continue
                if done.is_set():
                    with q_lock:
                        while out_q:
                            snap = out_q.pop(0)
                            if snap.generation == self._generation:
                                yield snap
                    break
                if self._stop.is_set() or generation != self._generation:
                    break
                time.sleep(0.03)
        finally:
            self._stop.set()
            try:
                engine.stop()
            except Exception:
                pass
            thread.join(timeout=2.0)
            if error_box.get("error") and generation == self._generation:
                raise error_box["error"]


def snapshot_to_wire(board: chess.Board, snap: InteractiveSnapshot) -> dict[str, Any]:
    """Convert a snapshot to the analyze-live SSE payload (candidates match /v1/analyze shape)."""
    from ..handlers.scoring import candidate_from_line
    from .types import SearchLine

    lines: list[SearchLine] = []
    for rank, info in enumerate(snap.infos, start=1):
        pv = tuple(info.get("pv") or ())
        if not pv:
            continue
        cp = mate = None
        if "score" in info:
            cp, mate = _score_parts(info["score"])
        lines.append(SearchLine(rank=rank, pv=pv, cp=cp, mate=mate, depth=int(info.get("depth") or snap.depth)))
    return {
        "type": "update",
        "generation": snap.generation,
        "engine": snap.engine.as_wire(),
        "depth": snap.depth,
        "seldepth": snap.seldepth,
        "nodes": snap.nodes,
        "nps": snap.nps,
        "time_ms": snap.time_ms,
        "multipv": snap.multipv,
        "candidates": [candidate_from_line(board, line) for line in lines],
    }

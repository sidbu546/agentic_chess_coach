"""Dedicated interactive Stockfish process for continuous UI analysis.

Isolated from the FIFO EnginePool used by coach skills and /v1/analyze.
One long-lived UCI process streams MultiPV updates; position changes stop the
current search and start a new one without quitting the process (TT retained
within a game session unless reset).

SimpleEngine has no stop(); interrupting a search requires AnalysisResult.stop()
on the active analysis handle. Protocol errors recover by restarting the process.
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
        self._analysis: chess.engine.SimpleAnalysisResult | None = None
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
            return self._spawn_unlocked()

    def _spawn_unlocked(self) -> EngineId:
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

    def _quit_engine_unlocked(self) -> None:
        engine = self._engine
        self._engine = None
        self._id = None
        self._degraded = True
        self._analysis = None
        if engine is None:
            return
        try:
            engine.quit()
        except Exception:
            try:
                engine.close()
            except Exception:
                pass

    def _restart_unlocked(self) -> EngineId:
        """Replace a wedged UCI process (e.g. after CommandState protocol errors)."""
        log.warning("interactive_engine_restarting")
        self._quit_engine_unlocked()
        return self._spawn_unlocked()

    def shutdown(self) -> None:
        self.stop_search()
        with self._lock:
            self._quit_engine_unlocked()
            log.info("interactive_engine_shutdown")

    def reset_game(self) -> None:
        """Force ucinewgame on the next search (new imported game / incompatible state)."""
        with self._lock:
            self._game_token = object()

    def stop_search(self) -> int:
        """Stop the current search; returns the generation that was stopped.

        Must not hold ``_lock`` while joining the analysis thread (the worker
        briefly needs the lock to publish/clear the analysis handle).
        """
        with self._lock:
            gen = self._generation
            self._stop.set()
            analysis = self._analysis
            thread = self._thread
        # SimpleEngine has no stop(); interrupt via the active analysis handle.
        if analysis is not None:
            try:
                analysis.stop()
            except Exception:
                pass
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3.0)
            timed_out = thread.is_alive()
        else:
            timed_out = False
        with self._lock:
            if self._thread is thread:
                self._thread = None
            if self._analysis is analysis:
                self._analysis = None
            if timed_out:
                log.warning("interactive_search_join_timeout generation=%s", gen)
                self._quit_engine_unlocked()
        return gen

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
        self.stop_search()

        with self._lock:
            if self._engine is None or self._id is None:
                self.start()
            assert self._engine is not None and self._id is not None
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
        restart_needed = threading.Event()

        def run() -> None:
            nonlocal engine, engine_id
            try:
                # Depth 99 → unbounded search until stop (interactive analysis).
                limit = chess.engine.Limit() if max_depth >= 99 else chess.engine.Limit(depth=max_depth)
                started = time.monotonic()
                last_emitted_depth = -1
                last_emit_nodes = 0
                # Keep one slot per multipv rank (1-indexed).
                slots: dict[int, dict] = {}

                def open_analysis():
                    return engine.analysis(board, limit, multipv=multipv, game=game)

                try:
                    analysis_cm = open_analysis()
                except (AssertionError, chess.engine.EngineError) as exc:
                    log.warning("interactive_analysis_start_failed err=%s; restarting", exc)
                    restart_needed.set()
                    with self._lock:
                        if generation != self._generation:
                            return
                        try:
                            engine_id = self._restart_unlocked()
                            engine = self._engine
                            assert engine is not None
                        except EngineUnavailable as unavailable:
                            error_box["error"] = unavailable
                            return
                    try:
                        analysis_cm = open_analysis()
                    except Exception as exc2:
                        error_box["error"] = exc2
                        log.exception("interactive_search_failed generation=%s", generation)
                        return

                with analysis_cm as analysis:
                    with self._lock:
                        if generation != self._generation:
                            try:
                                analysis.stop()
                            except Exception:
                                pass
                            return
                        self._analysis = analysis
                    try:
                        for info in analysis:
                            if self._stop.is_set() or generation != self._generation:
                                try:
                                    analysis.stop()
                                except Exception:
                                    pass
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
                    finally:
                        with self._lock:
                            if self._analysis is analysis:
                                self._analysis = None
            except Exception as exc:
                error_box["error"] = exc
                log.exception("interactive_search_failed generation=%s", generation)
                if isinstance(exc, (AssertionError, chess.engine.EngineError)):
                    restart_needed.set()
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
            # Only stop if this generation still owns the search. A newer stream()
            # already bumped generation and manages its own lifecycle.
            if generation == self._generation:
                self.stop_search()
            else:
                thread.join(timeout=0.1)
            with self._lock:
                if restart_needed.is_set() and generation == self._generation and self._engine is not None:
                    try:
                        self._quit_engine_unlocked()
                    except Exception:
                        pass
            if error_box.get("error") and generation == self._generation:
                raise error_box["error"]


def _pv_moves_wire(board: chess.Board, moves: tuple[chess.Move, ...] | list[chess.Move]) -> list[dict[str, str]]:
    """SAN/UCI PV steps without importing handlers (keeps engine layer below handlers)."""
    cursor = board.copy()
    out: list[dict[str, str]] = []
    for move in moves:
        out.append({"uci": move.uci(), "san": cursor.san(move)})
        cursor.push(move)
    return out


def _candidate_from_line(board: chess.Board, line: Any) -> dict[str, Any]:
    pv = _pv_moves_wire(board, line.pv)
    return {
        "rank": line.rank,
        "move": pv[0],
        "score": line.score_white,
        "pv": pv,
        "depth": line.depth,
    }


def snapshot_to_wire(board: chess.Board, snap: InteractiveSnapshot) -> dict[str, Any]:
    """Convert a snapshot to the analyze-live SSE payload (candidates match /v1/analyze shape)."""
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
        "candidates": [_candidate_from_line(board, line) for line in lines],
    }

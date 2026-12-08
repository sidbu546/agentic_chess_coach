"""One Stockfish process: start, configure, search, stop, kill, restart."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Sequence

import chess
import chess.engine

from .budgets import hard_timeout_s, soft_timeout_s, to_uci
from .types import EngineId, EngineTimeout, EngineUnavailable, SearchLine, SearchRequest, SearchResult

log = logging.getLogger("chess_service.engine.worker")


def _parse_engine_id(raw_name: str) -> EngineId:
    parts = (raw_name or "Stockfish").split()
    return EngineId(name=parts[0], version=" ".join(parts[1:]) or "unknown")


def _score_parts(score: chess.engine.PovScore) -> tuple[int | None, int | None]:
    white = score.white()
    if white.is_mate():
        return None, white.mate()
    return white.score(), None


def _stable_from_trace(trace: list[tuple[chess.Move | None, int | None, int | None]]) -> bool:
    """True when the last few iterative updates agreed on the same best move."""
    moves = [move for move, _, _ in trace if move is not None]
    if len(moves) < 3:
        return len(moves) >= 1
    return len(set(moves[-3:])) == 1


class EngineWorker:
    """Owns a single UCI engine process. Not safe for concurrent searches; the pool serialises."""

    def __init__(
        self,
        path: str | list[str],
        *,
        threads: int = 1,
        hash_mb: int = 64,
        hard_timeout_s: float = 30.0,
    ):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self.hard_timeout_default = hard_timeout_s
        self._engine: chess.engine.SimpleEngine | None = None
        self._id: EngineId | None = None
        self._lock = threading.Lock()

    @property
    def engine_id(self) -> EngineId | None:
        return self._id

    @property
    def alive(self) -> bool:
        return self._engine is not None

    def start(self) -> EngineId:
        with self._lock:
            return self._start_unlocked()

    def _start_unlocked(self) -> EngineId:
        self._stop_unlocked()
        try:
            engine = chess.engine.SimpleEngine.popen_uci(self.path)
            engine.configure({"Threads": self.threads, "Hash": self.hash_mb})
        except Exception as exc:
            self._engine = None
            self._id = None
            raise EngineUnavailable(f"Could not start Stockfish at {self.path!r}: {exc}") from exc
        self._engine = engine
        self._id = _parse_engine_id(engine.id.get("name", "Stockfish"))
        log.info("engine_started name=%s version=%s path=%s", self._id.name, self._id.version, self.path)
        return self._id

    def stop(self) -> None:
        with self._lock:
            self._stop_unlocked()

    def _stop_unlocked(self) -> None:
        engine = self._engine
        self._engine = None
        if engine is None:
            return
        try:
            engine.quit()
        except Exception:
            try:
                engine.close()
            except Exception:
                pass
        self._id = None

    def kill(self) -> None:
        """Force-kill the process. Used after a hard timeout."""
        with self._lock:
            self._kill_unlocked()

    def _kill_unlocked(self) -> None:
        engine = self._engine
        self._engine = None
        self._id = None
        if engine is None:
            return
        try:
            engine.close()
        except Exception:
            pass
        log.warning("engine_killed path=%s", self.path)

    def restart(self) -> EngineId:
        with self._lock:
            self._stop_unlocked()
            return self._start_unlocked()

    def search(self, request: SearchRequest) -> SearchResult:
        """Run one search. Caller must ensure no overlapping call on this worker."""
        with self._lock:
            if self._engine is None or self._id is None:
                raise EngineUnavailable("engine is not running")
            return self._search_unlocked(request)

    def _search_unlocked(self, request: SearchRequest) -> SearchResult:
        assert self._engine is not None and self._id is not None
        board = request.board()
        limit = to_uci(request.limit)
        root_moves = None
        if request.root_moves is not None:
            root_moves = [chess.Move.from_uci(uci) for uci in request.root_moves]

        soft_s = soft_timeout_s(request.limit)
        hard_s = hard_timeout_s(request.limit, self.hard_timeout_default)
        # Depth/node searches also get a soft time ceiling so a stuck engine cannot hang forever.
        if request.limit.movetime_ms is None:
            soft_limit = chess.engine.Limit(
                depth=limit.depth, nodes=limit.nodes, time=soft_s,
            )
        else:
            soft_limit = limit

        started = time.monotonic()
        box: dict = {}

        def run() -> None:
            try:
                box["infos"] = self._analyse(
                    board, soft_limit, request.multipv, root_moves, request.search_id)
            except Exception as exc:
                box["error"] = exc

        thread = threading.Thread(target=run, name=f"sf-search-{request.search_id}", daemon=True)
        thread.start()
        thread.join(timeout=hard_s)
        if thread.is_alive():
            log.error("engine_hard_timeout search_id=%s limit=%s hard_s=%.1f",
                      request.search_id, request.limit.describe(), hard_s)
            # Already holding self._lock; do not call kill() (would deadlock).
            self._kill_unlocked()
            raise EngineTimeout(f"engine hard timeout after {hard_s:.1f}s")

        if "error" in box:
            raise box["error"]

        infos, truncated, stable = box["infos"]
        elapsed_ms = int((time.monotonic() - started) * 1000)
        lines = tuple(self._line(rank, info) for rank, info in enumerate(infos, start=1)
                      if info.get("pv"))
        depth = max((info.get("depth", 0) for info in infos), default=0)
        nodes = max((info.get("nodes", 0) for info in infos), default=0)
        return SearchResult(
            id=request.search_id,
            lines=lines,
            depth=depth,
            nodes=nodes,
            time_ms=elapsed_ms,
            engine=self._id,
            truncated=truncated,
            stable=stable,
            from_cache=False,
        )

    def _analyse(
        self,
        board: chess.Board,
        limit: chess.engine.Limit,
        multipv: int,
        root_moves: Sequence[chess.Move] | None,
        search_id: str,
    ) -> tuple[list, bool, bool]:
        """Stream the search so we can record stability and detect soft stops."""
        assert self._engine is not None
        # New game token clears hash between searches for reproducibility.
        kwargs = {"multipv": multipv, "game": object()}
        if root_moves is not None:
            kwargs["root_moves"] = list(root_moves)

        trace: list[tuple[chess.Move | None, int | None, int | None]] = []
        truncated = False
        try:
            with self._engine.analysis(board, limit, **kwargs) as analysis:
                for info in analysis:
                    if info.get("multipv", 1) != 1:
                        continue
                    pv = info.get("pv") or []
                    best = pv[0] if pv else None
                    cp = mate = None
                    if "score" in info:
                        cp, mate = _score_parts(info["score"])
                    trace.append((best, cp, mate))
                # Aggregated MultiPV lines after the search ends (or is stopped).
                infos = [dict(item) for item in analysis.multipv if item.get("pv")]
        except chess.engine.EngineError as exc:
            raise EngineUnavailable(str(exc)) from exc
        except chess.engine.EngineTerminatedError as exc:
            self._engine = None
            self._id = None
            raise EngineUnavailable("engine process terminated during search") from exc
        # Soft truncation: a time ceiling ended a depth/node search early.
        if limit.time is not None and (limit.depth is not None or limit.nodes is not None):
            # If we never reached the requested depth/nodes, mark truncated.
            want_depth = limit.depth
            want_nodes = limit.nodes
            got_depth = max((i.get("depth", 0) for i in infos), default=0)
            got_nodes = max((i.get("nodes", 0) for i in infos), default=0)
            if want_depth is not None and got_depth < want_depth:
                truncated = True
            if want_nodes is not None and got_nodes < want_nodes:
                truncated = True
            if truncated:
                log.info("engine_soft_truncated search_id=%s depth=%s nodes=%s",
                         search_id, got_depth, got_nodes)

        return infos, truncated, _stable_from_trace(trace)

    @staticmethod
    def _line(rank: int, info: dict) -> SearchLine:
        pv = tuple(info.get("pv") or ())
        cp = mate = None
        if "score" in info:
            cp, mate = _score_parts(info["score"])
        return SearchLine(rank=rank, pv=pv, cp=cp, mate=mate, depth=int(info.get("depth") or 1))

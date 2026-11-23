"""Size-one engine pool: FIFO queue into a single worker thread.

Callers never talk to Stockfish directly. Concurrent searches wait their turn; one
request cannot cancel another's in-flight UCI command. A waiting caller that gives
up removes itself from the queue without touching the worker.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field

from .cache import SearchCache
from .types import (
    EngineId,
    EngineTimeout,
    EngineUnavailable,
    SearchRequest,
    SearchResult,
)
from .worker import EngineWorker

log = logging.getLogger("chess_service.engine.pool")


@dataclass
class _Job:
    request: SearchRequest
    future: Future
    enqueued_at: float = field(default_factory=time.monotonic)
    cancel: threading.Event = field(default_factory=threading.Event)


class EnginePool:
    """Pool of size one. The `size` argument exists so a later multi-worker pool can share the type."""

    def __init__(
        self,
        path: str | list[str],
        *,
        size: int = 1,
        threads: int = 1,
        hash_mb: int = 64,
        hard_timeout_s: float = 30.0,
        cache_size: int = 256,
        max_retries: int = 1,
    ):
        if size != 1:
            raise ValueError("Phase 2 only supports pool size 1")
        self.path = path
        self.size = size
        self.threads = threads
        self.hash_mb = hash_mb
        self.max_retries = max_retries
        self.cache = SearchCache(cache_size)
        self._worker = EngineWorker(path, threads=threads, hash_mb=hash_mb, hard_timeout_s=hard_timeout_s)
        self._jobs: queue.Queue[_Job | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self._started = threading.Event()
        self._start_error: BaseException | None = None
        self._id: EngineId | None = None
        self._degraded = True
        self._lock = threading.Lock()

    @property
    def engine_id(self) -> EngineId | None:
        return self._id

    @property
    def degraded(self) -> bool:
        return self._degraded or self._id is None

    def start(self) -> EngineId:
        if self._thread is not None:
            if self._start_error is not None:
                raise EngineUnavailable(str(self._start_error))
            if self._id is None:
                raise EngineUnavailable("engine failed to start")
            return self._id
        self._stopping.clear()
        self._started.clear()
        self._start_error = None
        self._thread = threading.Thread(target=self._run, name="chess-engine-pool", daemon=True)
        self._thread.start()
        if not self._started.wait(timeout=30):
            raise EngineUnavailable("engine worker thread did not start")
        if self._start_error is not None:
            raise EngineUnavailable(str(self._start_error))
        assert self._id is not None
        return self._id

    def stop(self) -> None:
        self._stopping.set()
        self._jobs.put(None)
        thread = self._thread
        if thread is not None:
            thread.join(timeout=10)
        self._thread = None
        self._worker.stop()
        self._id = None
        self._degraded = True

    def search(self, request: SearchRequest, *, cancel: threading.Event | None = None) -> SearchResult:
        """Enqueue a search and wait for the result.

        If `cancel` is set before the job starts, raises EngineUnavailable without
        running Stockfish. Cancellation after the search has started does not kill
        the engine; the result is still produced (and may be discarded by the caller).
        """
        if self._thread is None or self._stopping.is_set():
            raise EngineUnavailable("engine pool is not running")

        key = request.cache_key(self._id, self.threads, self.hash_mb) if self._id else None
        if key is not None:
            cached = self.cache.get(key)
            if cached is not None:
                log.info(
                    "engine_cache_hit search_id=%s limit=%s multipv=%s roots=%s",
                    request.search_id, request.limit.describe(), request.multipv,
                    None if request.root_moves is None else len(request.root_moves),
                )
                return cached

        future: Future = Future()
        job = _Job(request=request, future=future, cancel=cancel or threading.Event())
        self._jobs.put(job)
        log.info(
            "engine_enqueued search_id=%s queue_approx=%s limit=%s multipv=%s",
            request.search_id, self._jobs.qsize(), request.limit.describe(), request.multipv,
        )
        try:
            return future.result()
        finally:
            job.cancel.set()

    def _run(self) -> None:
        try:
            self._id = self._worker.start()
            self._degraded = False
        except BaseException as exc:
            self._start_error = exc
            self._degraded = True
            self._started.set()
            return
        self._started.set()
        log.info("engine_pool_ready version=%s", self._id.version if self._id else None)

        while not self._stopping.is_set():
            job = self._jobs.get()
            if job is None:
                break
            if job.cancel.is_set() or job.future.cancelled():
                if not job.future.done():
                    job.future.set_exception(EngineUnavailable("search cancelled before start"))
                continue
            wait_ms = int((time.monotonic() - job.enqueued_at) * 1000)
            try:
                result = self._execute(job.request)
            except Exception as exc:
                if not job.future.done():
                    job.future.set_exception(exc)
                continue
            log.info(
                "engine_search_done search_id=%s wait_ms=%s time_ms=%s depth=%s nodes=%s "
                "multipv=%s truncated=%s stable=%s from_cache=%s",
                result.id, wait_ms, result.time_ms, result.depth, result.nodes,
                len(result.lines), result.truncated, result.stable, result.from_cache,
            )
            if not job.future.done():
                job.future.set_result(result)

        self._worker.stop()
        self._degraded = True
        self._id = None

    def _execute(self, request: SearchRequest) -> SearchResult:
        assert self._id is not None
        key = request.cache_key(self._id, self.threads, self.hash_mb)
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        attempts = self.max_retries + 1
        last_error: BaseException | None = None
        for attempt in range(attempts):
            try:
                if not self._worker.alive:
                    self._id = self._worker.restart()
                    self._degraded = False
                result = self._worker.search(request)
                if not result.truncated:
                    self.cache.put(key, result)
                return result
            except EngineTimeout as exc:
                last_error = exc
                self._degraded = True
                log.warning("engine_timeout_retry search_id=%s attempt=%s", request.search_id, attempt + 1)
                try:
                    self._id = self._worker.restart()
                    self._degraded = False
                except EngineUnavailable as restart_exc:
                    last_error = restart_exc
                    self._degraded = True
                    break
            except EngineUnavailable as exc:
                last_error = exc
                self._degraded = True
                log.warning("engine_unavailable_retry search_id=%s attempt=%s err=%s",
                            request.search_id, attempt + 1, exc)
                try:
                    self._id = self._worker.restart()
                    self._degraded = False
                except EngineUnavailable as restart_exc:
                    last_error = restart_exc
                    break

        self._degraded = True
        if isinstance(last_error, EngineTimeout):
            raise last_error
        raise EngineUnavailable(str(last_error) if last_error else "engine unavailable")

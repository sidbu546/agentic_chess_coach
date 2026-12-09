"""In-process full-game analysis job store and lifecycle.

Persistence: jobs live in memory only. Process restart loses queued/running/completed
jobs; clients must resubmit. Engine Pool searches are not journaled.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..engine.pool import EnginePool
from .config import AnalysisConfig, config_from_request
from .document import InvalidGameDocument, ValidatedGameDocument, build_game_document
from .evidence import GameAnalysisResult
from .identity import job_id_new
from .pipeline import run_pipeline

log = logging.getLogger("chess_service.game_analysis.jobs")


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    cancelled = "cancelled"
    failed = "failed"


@dataclass
class JobRecord:
    job_id: str
    status: JobStatus
    created_at: float
    updated_at: float
    document: ValidatedGameDocument
    config: AnalysisConfig
    cancel: threading.Event = field(default_factory=threading.Event)
    progress: dict[str, Any] = field(default_factory=dict)
    result: GameAnalysisResult | None = None
    error: str | None = None
    thread: threading.Thread | None = None

    def as_wire(self, *, include_result: bool = True) -> dict[str, Any]:
        body: dict[str, Any] = {
            "job_id": self.job_id,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "game": self.document.as_wire(),
            "config_id": self.config.config_id,
            "config": self.config.as_dict(),
            "progress": self.progress,
            "error": self.error,
        }
        if include_result and self.result is not None:
            body["result"] = self.result.as_wire()
        elif self.result is not None:
            body["result_summary"] = {
                "status": self.result.status,
                "ply_count": len(self.result.plies),
                "critical_moment_count": len(self.result.critical_moments),
                "diagnostics": self.result.diagnostics,
            }
        return body


class GameAnalysisJobStore:
    """FIFO background runner over the shared EnginePool (not InteractiveEngine)."""

    def __init__(self, pool: EnginePool | None, *, max_jobs: int = 32):
        self.pool = pool
        self.max_jobs = max_jobs
        self._lock = threading.RLock()
        self._jobs: dict[str, JobRecord] = {}
        self._queue: list[str] = []
        self._worker: threading.Thread | None = None
        self._wake = threading.Event()
        self._stopping = threading.Event()

    def start(self) -> None:
        if self._worker is not None:
            return
        self._stopping.clear()
        self._worker = threading.Thread(target=self._run, name="game-analysis-jobs", daemon=True)
        self._worker.start()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        with self._lock:
            for job in self._jobs.values():
                job.cancel.set()
        thread = self._worker
        if thread is not None:
            thread.join(timeout=5)
        self._worker = None

    def submit(self, request: dict[str, Any]) -> JobRecord:
        if self.pool is None:
            raise InvalidGameDocument("Engine pool unavailable for game analysis")
        doc = build_game_document(request)
        config = config_from_request(request.get("config"))
        now = time.time()
        job = JobRecord(
            job_id=job_id_new(),
            status=JobStatus.queued,
            created_at=now,
            updated_at=now,
            document=doc,
            config=config,
            progress={
                "stage": "queued",
                "positions_analyzed": 0,
                "total_positions": max(0, doc.move_count()),
            },
        )
        with self._lock:
            self._trim_unlocked()
            self._jobs[job.job_id] = job
            self._queue.append(job.job_id)
        self._wake.set()
        log.info(
            "game_analysis_queued job=%s game=%s moves=%s config=%s",
            job.job_id, doc.game_id, doc.move_count(), config.config_id,
        )
        return job

    def get(self, job_id: str) -> JobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> JobRecord | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            job.cancel.set()
            if job.status == JobStatus.queued:
                job.status = JobStatus.cancelled
                job.updated_at = time.time()
                job.progress = {**job.progress, "stage": "cancelled", "cancelled": True}
                if job.job_id in self._queue:
                    self._queue.remove(job.job_id)
            return job

    def _trim_unlocked(self) -> None:
        if len(self._jobs) < self.max_jobs:
            return
        # Drop oldest terminal jobs first.
        terminal = [
            j for j in self._jobs.values()
            if j.status in (JobStatus.completed, JobStatus.cancelled, JobStatus.failed)
        ]
        terminal.sort(key=lambda j: j.updated_at)
        for job in terminal:
            if len(self._jobs) < self.max_jobs:
                break
            self._jobs.pop(job.job_id, None)

    def _run(self) -> None:
        while not self._stopping.is_set():
            job_id = None
            with self._lock:
                if self._queue:
                    job_id = self._queue.pop(0)
            if job_id is None:
                self._wake.wait(timeout=0.5)
                self._wake.clear()
                continue
            with self._lock:
                job = self._jobs.get(job_id)
            if job is None or job.cancel.is_set():
                if job is not None:
                    job.status = JobStatus.cancelled
                    job.updated_at = time.time()
                continue
            self._execute(job)

    def _execute(self, job: JobRecord) -> None:
        assert self.pool is not None
        job.status = JobStatus.running
        job.updated_at = time.time()
        job.progress = {
            "stage": "stage1",
            "positions_analyzed": 0,
            "total_positions": max(0, job.document.move_count()),
        }

        def on_progress(p: dict[str, Any]) -> None:
            job.progress = p
            job.updated_at = time.time()

        try:
            result = run_pipeline(
                job.document,
                self.pool,
                job.config,
                cancel=job.cancel,
                on_progress=on_progress,
            )
            job.result = result
            if job.cancel.is_set():
                job.status = JobStatus.cancelled
                result.status = "partial"
            else:
                job.status = JobStatus.completed
            job.progress = {
                **job.progress,
                "stage": "done",
                "positions_analyzed": len(result.plies),
                "cancelled": job.cancel.is_set(),
            }
        except Exception as exc:
            log.exception("game_analysis_failed job=%s", job.job_id)
            job.status = JobStatus.failed
            job.error = str(exc)
            job.progress = {**job.progress, "stage": "failed", "error": str(exc)}
        finally:
            job.updated_at = time.time()

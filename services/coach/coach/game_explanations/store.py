"""In-memory Game Explanation job store (session-scoped; lost on restart)."""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any


class ExplanationStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def create(self, artifact: dict[str, Any], *, request: dict[str, Any]) -> str:
        eid = artifact.get("explanation_id") or uuid.uuid4().hex[:12]
        artifact["explanation_id"] = eid
        with self._lock:
            self._jobs[eid] = {
                "explanation_id": eid,
                "created_at": time.time(),
                "updated_at": time.time(),
                "request": request,
                "artifact": artifact,
                "cancel_requested": False,
            }
        return eid

    def get(self, explanation_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(explanation_id)
            return dict(job) if job else None

    def update_artifact(self, explanation_id: str, artifact: dict[str, Any]) -> None:
        with self._lock:
            job = self._jobs.get(explanation_id)
            if not job:
                return
            job["artifact"] = artifact
            job["updated_at"] = time.time()

    def request_cancel(self, explanation_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(explanation_id)
            if not job:
                return None
            job["cancel_requested"] = True
            art = job["artifact"]
            if art.get("status") not in ("completed", "failed", "cancelled", "partial"):
                art["status"] = "cancelled"
                art.setdefault("diagnostics", {})["cancelled"] = True
            job["updated_at"] = time.time()
            return dict(job)

    def cancel_requested(self, explanation_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(explanation_id)
            return bool(job and job.get("cancel_requested"))

    def find_compatible(
        self,
        *,
        game_id: str | None,
        revision_id: str | None,
        analysis_job_id: str | None,
        perspective: str,
    ) -> dict[str, Any] | None:
        """Reuse a completed artifact for the same game/review/perspective."""
        with self._lock:
            for job in self._jobs.values():
                art = job.get("artifact") or {}
                if art.get("status") not in ("completed", "partial"):
                    continue
                if perspective and art.get("perspective") != perspective:
                    continue
                if analysis_job_id and art.get("analysis_job_id") == analysis_job_id:
                    return dict(job)
                if game_id and revision_id and art.get("game_id") == game_id and art.get("revision_id") == revision_id:
                    return dict(job)
        return None

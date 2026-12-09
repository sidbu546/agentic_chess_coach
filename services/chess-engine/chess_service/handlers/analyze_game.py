"""POST/GET handlers for Phase 9A full-game analysis jobs (UI/service API)."""
from __future__ import annotations

from ..game_analysis.document import InvalidGameDocument
from ..game_analysis.jobs import GameAnalysisJobStore


def submit_game_analysis(store: GameAnalysisJobStore | None, body: dict) -> dict:
    if store is None:
        raise InvalidGameDocument("Game analysis job store is not available")
    job = store.submit(body)
    return job.as_wire(include_result=False)


def get_game_analysis(store: GameAnalysisJobStore | None, job_id: str) -> dict | None:
    if store is None:
        return None
    job = store.get(job_id)
    if job is None:
        return None
    return job.as_wire(include_result=True)


def cancel_game_analysis(store: GameAnalysisJobStore | None, job_id: str) -> dict | None:
    if store is None:
        return None
    job = store.cancel(job_id)
    if job is None:
        return None
    return job.as_wire(include_result=True)

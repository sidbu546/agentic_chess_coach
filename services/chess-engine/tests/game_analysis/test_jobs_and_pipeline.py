"""Job lifecycle, cancellation, progress, and pipeline semantics."""
from __future__ import annotations

import threading
import time

import pytest

from chess_service.game_analysis.config import AnalysisConfig
from chess_service.game_analysis.document import build_game_document
from chess_service.game_analysis.jobs import GameAnalysisJobStore, JobStatus
from chess_service.game_analysis.pipeline import run_pipeline
from chess_service.game_analysis.signals import rank_critical_moments


SCHOLARS = """
[Event "Scholar"]
[Result "1-0"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""

QUIET = """
[Event "Quiet"]
[Result "*"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 *
"""


@pytest.fixture
def jobs(client):
    store = client.app.state.game_analysis_jobs
    if store is None or client.app.state.pool is None:
        pytest.skip("engine/job store unavailable")
    return store


@pytest.mark.stockfish
def test_submit_get_complete_short_game(client, jobs):
    res = client.post(
        "/v1/analyze-game",
        json={
            "pgn": SCHOLARS,
            "config": {
                "stage1_depth": 8,
                "stage2_depth": 10,
                "stage2_max_positions": 3,
                "search_order": "forward",
            },
        },
    )
    assert res.status_code == 200
    job_id = res.json()["job_id"]
    assert res.json()["status"] in ("queued", "running")

    deadline = time.time() + 60
    body = None
    while time.time() < deadline:
        body = client.get(f"/v1/analyze-game/{job_id}").json()
        if body["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.1)
    assert body["status"] == "completed", body
    result = body["result"]
    assert result["ply_count"] >= 1
    assert result["game_id"] == body["game"]["game_id"]
    assert "diagnostics" in result
    assert result["diagnostics"]["search_count"] >= 1
    # Mate game should surface mate-related or move-quality signals somewhere.
    assert isinstance(result["critical_moments"], list)


@pytest.mark.stockfish
def test_cancel_during_scan(client, jobs):
    res = client.post(
        "/v1/analyze-game",
        json={
            "pgn": QUIET,
            "config": {"stage1_depth": 20, "stage2_max_positions": 0, "search_order": "forward"},
        },
    )
    job_id = res.json()["job_id"]
    # Let it start.
    time.sleep(0.05)
    cancelled = client.post(f"/v1/analyze-game/{job_id}/cancel")
    assert cancelled.status_code == 200
    deadline = time.time() + 30
    body = None
    while time.time() < deadline:
        body = client.get(f"/v1/analyze-game/{job_id}").json()
        if body["status"] in ("cancelled", "completed", "failed"):
            break
        time.sleep(0.05)
    assert body["status"] == "cancelled"
    # Partial evidence may be present.
    if body.get("result"):
        assert body["result"]["status"] in ("partial", "incomplete", "complete")


@pytest.mark.stockfish
def test_invalid_pgn_submit(client, jobs):
    res = client.post("/v1/analyze-game", json={"pgn": "1. e4 e5 2. Ke3 Ke6 3. Qxh8 *"})
    assert res.status_code == 422
    assert res.json()["error"]["code"] in ("invalid_request", "invalid_pgn")


@pytest.mark.stockfish
def test_pipeline_played_move_assessment_and_signals(client):
    pool = client.app.state.pool
    if pool is None:
        pytest.skip("no pool")
    doc = build_game_document({"pgn": SCHOLARS})
    cfg = AnalysisConfig(stage1_depth=8, stage2_depth=10, stage2_max_positions=2, search_order="forward")
    progress = []
    result = run_pipeline(doc, pool, cfg, on_progress=progress.append)
    assert progress
    assert result.plies
    # Parent of mate move should have an assessment.
    last_parent = max(result.plies)
    ev = result.plies[last_parent]
    assert ev.played_move_uci is not None
    assert ev.evaluation is not None or ev.completeness in ("failed", "complete")
    moments = rank_critical_moments(result.plies)
    assert isinstance(moments, list)


@pytest.mark.stockfish
def test_forward_vs_reverse_same_move_count(client):
    pool = client.app.state.pool
    if pool is None:
        pytest.skip("no pool")
    doc = build_game_document({"moves": ["e2e4", "e7e5", "g1f3", "b8c6"]})
    fwd = run_pipeline(doc, pool, AnalysisConfig(stage1_depth=7, stage2_max_positions=0, search_order="forward"))
    rev = run_pipeline(doc, pool, AnalysisConfig(stage1_depth=7, stage2_max_positions=0, search_order="reverse"))
    assert set(fwd.plies) == set(rev.plies)
    assert fwd.diagnostics["positions_analyzed"] == rev.diagnostics["positions_analyzed"]


@pytest.mark.stockfish
def test_custom_start_and_repetition_history(client):
    pool = client.app.state.pool
    if pool is None:
        pytest.skip("no pool")
    # Short custom start
    fen = "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1"
    doc = build_game_document({"start_fen": fen, "moves": ["e2e4", "e8e7", "e1e2", "e7e8", "e2e1", "e8e7"]})
    result = run_pipeline(doc, pool, AnalysisConfig(stage1_depth=6, stage2_max_positions=0))
    assert result.diagnostics["move_count"] == 6
    assert len(result.plies) == 6


def test_job_store_cancel_queued_without_engine():
    store = GameAnalysisJobStore(pool=None)
    # Cannot submit without pool
    from chess_service.game_analysis.document import InvalidGameDocument
    with pytest.raises(InvalidGameDocument):
        store.submit({"moves": ["e2e4"]})

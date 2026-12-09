"""Continuous interactive analysis via POST /v1/analyze-live (SSE)."""
from __future__ import annotations

import json

import pytest


def _parse_sse(raw: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    event_name = "message"
    data_lines: list[str] = []
    for line in raw.splitlines():
        if line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
        elif line == "" and data_lines:
            payload = json.loads("\n".join(data_lines))
            events.append((event_name, payload))
            event_name = "message"
            data_lines = []
    if data_lines:
        events.append((event_name, json.loads("\n".join(data_lines))))
    return events


@pytest.mark.stockfish
def test_analyze_live_streams_increasing_depth(client):
    if client.app.state.interactive is None:
        pytest.skip("interactive engine unavailable")

    with client.stream(
        "POST",
        "/v1/analyze-live",
        json={"position": {"moves": []}, "multipv": 2, "max_depth": 10},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        raw = "".join(response.iter_text())

    events = _parse_sse(raw)
    types = [e[0] for e in events]
    assert "started" in types
    updates = [p for name, p in events if name == "update"]
    assert len(updates) >= 2, f"expected multiple depth updates, got {len(updates)}"
    depths = [u["depth"] for u in updates]
    assert max(depths) >= min(depths)
    assert depths[-1] >= depths[0]
    # Depth should progress for a non-trivial search.
    assert max(depths) >= 4
    last = updates[-1]
    assert last["candidates"]
    assert last["candidates"][0]["score"]["pov"] == "white"
    assert last["nodes"] > 0


@pytest.mark.stockfish
def test_analyze_live_rejects_stale_when_unavailable(client_no_engine):
    response = client_no_engine.post(
        "/v1/analyze-live",
        json={"position": {"moves": []}, "multipv": 1, "max_depth": 6},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "engine_unavailable"

"""POST /v1/analyze-live: SSE stream of continuous interactive Stockfish analysis.

Uses the dedicated InteractiveEngine (not the FIFO coach pool).
"""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator

from .. import SCHEMA_VERSION
from ..engine.interactive import InteractiveEngine, snapshot_to_wire
from ..engine.types import EngineUnavailable
from ..errors import ContractError
from ..rules.status import game_status
from . import contract_v02 as wire
from .boards import board_from_ref

log = logging.getLogger("chess_service.handlers.analyze_live")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


def analyze_live_events(
    request: dict,
    interactive: InteractiveEngine | None,
) -> Iterator[str]:
    """Yield SSE chunks for one interactive analysis session.

    Stops when the search ends, the client closes the generator, or stop_search
    is invoked (e.g. a newer session bumps the generation).
    """
    if interactive is None:
        yield _sse("error", {"type": "error", "code": "engine_unavailable",
                             "message": "Interactive Stockfish is not available"})
        return

    try:
        board = board_from_ref(request["position"])
    except ContractError as exc:
        yield _sse("error", {"type": "error", "code": exc.code, "message": exc.message,
                             "details": exc.details})
        return

    multipv = int(request.get("multipv") or 3)
    multipv = max(1, min(5, multipv))
    max_depth = int(request.get("max_depth") or 40)
    max_depth = max(1, min(99, max_depth))
    if request.get("reset_game"):
        interactive.reset_game()

    status = game_status(board)
    position = wire.position(board)
    started = {
        "type": "started",
        "schema_version": SCHEMA_VERSION,
        "position": position,
        "status": wire.status(status),
        "multipv": multipv,
        "max_depth": max_depth,
        "engine": interactive.engine_id.as_wire() if interactive.engine_id else None,
    }
    yield _sse("started", started)

    if status.is_game_over:
        engine_wire = (
            interactive.engine_id.as_wire()
            if interactive.engine_id
            else {"name": "Stockfish", "version": "unknown"}
        )
        yield _sse("update", {
            "type": "update",
            "generation": 0,
            "engine": engine_wire,
            "depth": 0,
            "seldepth": 0,
            "nodes": 0,
            "nps": 0,
            "time_ms": 0,
            "multipv": multipv,
            "candidates": [],
            "terminal": True,
        })
        yield _sse("stopped", {"type": "stopped", "reason": "terminal"})
        return

    generation = 0
    try:
        for snap in interactive.stream(board, multipv=multipv, max_depth=max_depth):
            generation = snap.generation
            payload = snapshot_to_wire(board, snap)
            payload["position_fen"] = board.fen()
            yield _sse("update", payload)
        yield _sse("stopped", {"type": "stopped", "reason": "complete", "generation": generation})
    except EngineUnavailable as exc:
        yield _sse("error", {"type": "error", "code": "engine_unavailable", "message": str(exc)})
    except GeneratorExit:
        # Closing this generator closes interactive.stream(), which stops the owned search.
        raise
    except Exception as exc:
        log.exception("analyze_live_failed")
        yield _sse("error", {"type": "error", "code": "internal", "message": str(exc)})

"""POST /v1/analyze: engine analysis. No engine exists yet."""
from __future__ import annotations

from ..errors import engine_unavailable
from .boards import board_from_ref


def analyze(request: dict) -> dict:
    """Check the position, then report that there is no engine.

    Position errors come first so that a bad request gets the same 422 it will get
    once the engine exists.
    """
    board_from_ref(request["position"])
    raise engine_unavailable()

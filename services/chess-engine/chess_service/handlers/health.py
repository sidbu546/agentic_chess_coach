"""GET /v1/health."""
from __future__ import annotations

from .. import SCHEMA_VERSION


def health() -> dict:
    """The service is up; engine endpoints are not. `engine` is null until an engine exists."""
    return {"schema_version": SCHEMA_VERSION, "status": "degraded", "engine": None}

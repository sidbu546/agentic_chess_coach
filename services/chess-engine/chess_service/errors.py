"""Errors that map to the contract's ErrorResponse."""
from __future__ import annotations


class ContractError(Exception):
    """An error the API reports as `{"error": {"code", "message", "details"?}}`."""

    def __init__(self, code: str, message: str, status: int = 422, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details

    def body(self) -> dict:
        error: dict = {"code": self.code, "message": self.message}
        if self.details:
            error["details"] = self.details
        return {"error": error}


def engine_unavailable() -> ContractError:
    """503 for engine endpoints. Phase 1 has no engine at all."""
    return ContractError(
        "engine_unavailable",
        "No chess engine is available: this build of the service is rules-only.",
        status=503,
    )

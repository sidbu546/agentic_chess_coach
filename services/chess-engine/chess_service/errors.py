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


def engine_unavailable(message: str | None = None) -> ContractError:
    """503 for engine endpoints when Stockfish is missing or unusable."""
    return ContractError(
        "engine_unavailable",
        message or "No chess engine is available.",
        status=503,
    )


def engine_timeout(message: str | None = None) -> ContractError:
    """503 when a search hit the hard watchdog."""
    return ContractError(
        "engine_timeout",
        message or "The chess engine timed out.",
        status=503,
    )

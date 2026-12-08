"""Shared test helpers: the contract package, its fixtures, and the reference implementation.

`packages/analysis-schema/tools/chessref.py` is the reference that produced the
contract fixtures. The service does not import it; the tests use it as an oracle.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
SERVICE_ROOT = REPO_ROOT / "services" / "chess-engine"
CONTRACT_DIR = REPO_ROOT / "packages" / "analysis-schema"

sys.path.insert(0, str(CONTRACT_DIR / "tools"))
import chessref as reference  # noqa: E402
import schema as contract_schema  # noqa: E402

from chess_service.errors import ContractError  # noqa: E402

EXAMPLES = [json.loads(path.read_text()) for path in sorted((CONTRACT_DIR / "examples").glob("*.json"))]
EXAMPLE_IDS = [example["name"] for example in EXAMPLES]

# Fixtures that need a real engine. Phase 1 has none, so these cannot match yet.
ENGINE_FIXTURES = {"start-analyze", "mate-in-one-analyze", "checkmate-analyze", "compare-italian",
                   "verify-mate-claims",
                   "review-move-best", "review-move-effectively-equal", "review-move-slightly-worse",
                   "review-move-concrete", "review-move-gradual",
                   "analyze-threats-hanging", "analyze-tactics-hanging",
                   "analyze-strategy-open-file",
                   "analyze-endgame-conversion"}


def schema_errors(schema_name: str, instance) -> list[str]:
    """Violations of a named contract schema, using the contract package's own validator."""
    return contract_schema.errors(schema_name, instance)


def outcome(function, request: dict):
    """Call an endpoint function of either implementation and normalise the result.

    Returns ("ok", body) or ("error", status, body) so that two implementations can
    be compared with `==`, errors included.
    """
    try:
        return ("ok", function(request))
    except (ContractError, reference.ContractError) as exc:
        return ("error", exc.status, exc.body())


def reference_verify(request: dict) -> dict:
    """The reference's /v1/verify with no engine, which is what Phase 1 has."""
    return reference.verify(request, None)

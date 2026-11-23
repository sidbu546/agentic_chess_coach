"""The shared contract fixtures, replayed over HTTP against the real application.

This applies the same checks as `packages/analysis-schema/tests/test_contract.py`
(`test_live_server`), and reuses that file's `check_semantics`, so the service is
held to the contract's own definition of correct. The difference is that it runs
in-process, without starting a server, and that it states what Phase 1 does for
the five fixtures that need an engine instead of failing on them.
"""
from __future__ import annotations

import importlib.util

import pytest

from tests.support import CONTRACT_DIR, ENGINE_FIXTURES, EXAMPLE_IDS, EXAMPLES, schema_errors

_spec = importlib.util.spec_from_file_location("shared_contract_tests", CONTRACT_DIR / "tests" / "test_contract.py")
shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shared)

RULES_PATHS = {"/v1/position", "/v1/move", "/v1/game"}
DETERMINISTIC = [e for e in EXAMPLES if e["name"] not in ENGINE_FIXTURES]
NEEDS_ENGINE = [e for e in EXAMPLES if e["name"] in ENGINE_FIXTURES]


def call(client, example: dict):
    if example["method"] == "GET":
        return client.get(example["path"])
    return client.post(example["path"], json=example["request"])


def test_fixture_inventory():
    """25 fixtures: 20 need no engine, 5 do. If this changes, the lists above need a look."""
    assert len(EXAMPLES) == 25 and len(DETERMINISTIC) == 20 and len(NEEDS_ENGINE) == 5
    assert shared.RULES_PATHS == RULES_PATHS
    by_path: dict[str, int] = {}
    for example in DETERMINISTIC:
        by_path[example["path"]] = by_path.get(example["path"], 0) + 1
    assert by_path == {"/v1/health": 1, "/v1/position": 9, "/v1/move": 5, "/v1/game": 2, "/v1/verify": 2,
                       "/v1/analyze": 1}


@pytest.mark.parametrize("example", DETERMINISTIC, ids=[e["name"] for e in DETERMINISTIC])
def test_deterministic_fixture(client, example):
    response = call(client, example)
    body = response.json()
    assert response.status_code == example["status"], body
    _, response_schema = shared.contract.ENDPOINTS[(example["method"], example["path"])]
    assert not schema_errors(response_schema if response.status_code == 200 else "ErrorResponse", body)
    expected = example["response"]
    if response.status_code != 200:
        assert body["error"]["code"] == expected["error"]["code"]
        return
    shared.check_semantics(example, body)
    if example["path"] in RULES_PATHS:
        # the contract allows facts in any order; the service matches the fixture order as well
        assert shared.same_unordered(body.get("facts", []), expected.get("facts", []))
        assert body == expected
    if example["path"] == "/v1/verify":
        assert body == expected  # rules-only claims: verdicts, reasons and facts are all deterministic
    if example["path"] == "/v1/health":
        # the fixture shows a running engine; Phase 1 reports the same shape with none
        assert body == {"schema_version": expected["schema_version"], "status": "degraded", "engine": None}


@pytest.mark.parametrize("example", NEEDS_ENGINE, ids=[e["name"] for e in NEEDS_ENGINE])
def test_engine_fixture_fails_cleanly_until_the_engine_exists(client, example):
    """Phase 2 replaces these expectations with the fixture's own."""
    response = call(client, example)
    body = response.json()
    if example["path"] in ("/v1/analyze", "/v1/compare"):
        assert response.status_code == 503
        assert not schema_errors("ErrorResponse", body) and body["error"]["code"] == "engine_unavailable"
        return
    # /v1/verify: 200, engine-backed claims unverifiable, the rules-backed one exactly as in the fixture
    assert example["name"] == "verify-mate-claims" and response.status_code == 200
    assert not schema_errors("VerifyResponse", body)
    shared.check_semantics(example, body)
    kinds = {claim["id"]: claim["type"] for claim in example["request"]["claims"]}
    expected = {result["id"]: result for result in example["response"]["results"]}
    for result in body["results"]:
        if kinds[result["id"]] in ("mate_in", "best_move", "better_than"):
            assert result == {"id": result["id"], "verdict": "unverifiable", "reason": "engine unavailable"}
        else:
            assert result == expected[result["id"]]


def test_every_fixture_is_accounted_for():
    assert sorted(e["name"] for e in DETERMINISTIC + NEEDS_ENGINE) == sorted(EXAMPLE_IDS)

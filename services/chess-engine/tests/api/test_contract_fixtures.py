"""The shared contract fixtures, replayed over HTTP against the real application."""
from __future__ import annotations

import importlib.util

import pytest

from tests.conftest import HAS_STOCKFISH
from tests.support import CONTRACT_DIR, ENGINE_FIXTURES, EXAMPLE_IDS, EXAMPLES, schema_errors

_spec = importlib.util.spec_from_file_location("shared_contract_tests", CONTRACT_DIR / "tests" / "test_contract.py")
shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shared)

# Keep in sync with packages/analysis-schema/tests/test_contract.py RULES_PATHS.
# Opening/endgame/tablebase use semantic checks above, not byte-exact equality.
RULES_PATHS = {"/v1/position", "/v1/move", "/v1/game"}
DETERMINISTIC = [e for e in EXAMPLES if e["name"] not in ENGINE_FIXTURES]
NEEDS_ENGINE = [e for e in EXAMPLES if e["name"] in ENGINE_FIXTURES]


def call(client, example: dict):
    if example["method"] == "GET":
        return client.get(example["path"])
    return client.post(example["path"], json=example["request"])


def test_fixture_inventory():
    assert len(EXAMPLES) == 37 and len(DETERMINISTIC) == 23 and len(NEEDS_ENGINE) == 14
    assert shared.RULES_PATHS == RULES_PATHS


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
    if example["path"] == "/v1/opening-context":
        # Timing and cache stats vary; compare stable payload fields only.
        assert body["schema_version"] == expected["schema_version"]
        assert body["prompt_text"]
        assert body["meta"]["stockfish_searches"] == 0
        assert body["meta"]["llm_calls"] == 0
        assert body.get("direct_answer") == expected.get("direct_answer")
        return
    if example["path"] == "/v1/endgame-context":
        assert body["schema_version"] == expected["schema_version"]
        assert body["prompt_text"]
        assert body["meta"]["stockfish_searches"] == 0
        assert body["meta"]["llm_calls"] == 0
        assert body["prompt_context"]["projection"] == example["request"].get("projection", "position_technique")
        assert "package" in body and body["package"].get("schema") == "endgame_context_v8b"
        return
    if example["path"] == "/v1/tablebase-probe":
        # Coverage depends on installed tables / remote; assert contract + no Stockfish.
        assert body["schema_version"] == expected["schema_version"]
        assert body["meta"]["stockfish_searches"] == 0
        assert body["meta"]["llm_calls"] == 0
        assert body["position"]["piece_count"] == expected["position"]["piece_count"]
        assert body["probe_status"] in {
            "ok",
            "terminal_no_probe",
            "ineligible",
            "unsupported_piece_count",
            "tables_missing",
            "provider_unavailable",
            "provider_error",
            "budget_exhausted",
            "uncertain",
        }
        assert isinstance(body["limitations"], list) and body["limitations"]
        return
    if example["path"] in RULES_PATHS:
        assert shared.same_unordered(body.get("facts", []), expected.get("facts", []))
        assert body == expected
    if example["path"] == "/v1/verify":
        assert body == expected
    if example["path"] == "/v1/health":
        if client.app.state.pool is None:
            assert body == {"schema_version": expected["schema_version"], "status": "degraded", "engine": None}
        else:
            assert body == expected


@pytest.mark.parametrize("example", NEEDS_ENGINE, ids=[e["name"] for e in NEEDS_ENGINE])
def test_engine_fixture(client, example):
    if not HAS_STOCKFISH or client.app.state.pool is None:
        # Without Stockfish: analyze/compare are 503; verify engine claims unverifiable.
        response = call(client, example)
        body = response.json()
        if example["path"] in (
            "/v1/analyze", "/v1/compare", "/v1/review-move",
            "/v1/analyze-threats", "/v1/analyze-tactics", "/v1/analyze-strategy",
            "/v1/analyze-endgame",
        ):
            assert response.status_code == 503
            assert body["error"]["code"] == "engine_unavailable"
            return
        assert example["name"] == "verify-mate-claims" and response.status_code == 200
        kinds = {claim["id"]: claim["type"] for claim in example["request"]["claims"]}
        expected = {result["id"]: result for result in example["response"]["results"]}
        for result in body["results"]:
            if kinds[result["id"]] in ("mate_in", "best_move", "better_than"):
                assert result["verdict"] == "unverifiable"
            else:
                assert result == expected[result["id"]]
        return

    response = call(client, example)
    body = response.json()
    assert response.status_code == example["status"], body
    _, response_schema = shared.contract.ENDPOINTS[(example["method"], example["path"])]
    assert not schema_errors(response_schema if response.status_code == 200 else "ErrorResponse", body)
    shared.check_semantics(example, body)
    expected = example["response"]
    if example["path"] == "/v1/verify":
        verdicts = [(r["id"], r["verdict"]) for r in body["results"]]
        assert verdicts == [(r["id"], r["verdict"]) for r in expected["results"]]
    if example["name"] == "mate-in-one-analyze":
        top = body["analysis"]["candidates"][0]
        assert top["move"]["uci"] == "h5f7" and top["score"] == {"type": "mate", "value": 1, "pov": "white"}
        assert body["analysis"]["engine"] == {"name": "Stockfish", "version": "17.1"}
    if example["path"] == "/v1/review-move":
        assert body["verdict"] == expected["verdict"]
        assert body["explanation"]["mode"] == expected["explanation"]["mode"]
        if expected["explanation"]["anchor"] is not None:
            assert body["explanation"]["anchor"]["kind"] == expected["explanation"]["anchor"]["kind"]
    if example["path"] == "/v1/analyze-threats":
        assert body["objective"] == expected["objective"]
        assert body["budget"]["name"] == "threat_analysis"
        assert any(
            (t.get("candidate") or {}).get("uci") == "a3b4" or t.get("candidate_kind") == "capture_hanging"
            for t in body["threats"]
        )
    if example["path"] == "/v1/analyze-tactics":
        assert body["objective"] == expected["objective"]
        assert body["budget"]["name"] == "tactical_mechanism"
        assert any(m.get("kind") == "hanging_capture" for m in body["mechanisms"])
    if example["path"] == "/v1/analyze-strategy":
        assert body["objective"] == expected["objective"]
        assert body["budget"]["name"] == "strategic_reasoning"
        assert body["positional_facts"] is not None
        assert isinstance(body["plans"], list)
    if example["path"] == "/v1/analyze-endgame":
        assert body["objective"] == expected["objective"]
        assert body["budget"]["name"] == "endgame_investigation"
        assert body["support_status"] is not None
        assert body["provenance"]["skill"] == "endgame_investigation"


def test_every_fixture_is_accounted_for():
    assert sorted(e["name"] for e in DETERMINISTIC + NEEDS_ENGINE) == sorted(EXAMPLE_IDS)

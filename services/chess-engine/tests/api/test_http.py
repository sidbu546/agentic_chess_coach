"""HTTP behaviour: validation, error shapes and status codes, validation order, CORS."""
from __future__ import annotations

import json

import chess
import pytest
from fastapi.testclient import TestClient

from chess_service.api import app as app_module
from chess_service.api.app import create_app
from chess_service.config import Settings
from tests.corpus import EDGE_FENS
from tests.support import schema_errors

POST_PATHS = ["/v1/position", "/v1/move", "/v1/game", "/v1/analyze", "/v1/compare", "/v1/verify"]
START = {"moves": []}

# A valid request body for every POST endpoint.
VALID = {
    "/v1/position": {"position": START},
    "/v1/move": {"position": START, "move": "e2e4"},
    "/v1/game": {"pgn": "1. e4 e5 *"},
    "/v1/analyze": {"position": START},
    "/v1/compare": {"position": START, "moves": ["e2e4", "d2d4"]},
    "/v1/verify": {"position": START, "claims": [{"id": "a", "type": "legal_move", "move": "e2e4"}]},
}
RESPONSE_SCHEMA = {"/v1/position": "PositionResponse", "/v1/move": "MoveResponse", "/v1/game": "GameResponse",
                   "/v1/verify": "VerifyResponse"}


def error(response, status: int, code: str) -> dict:
    """Assert an ErrorResponse with this status and code; return its `error` object."""
    assert response.status_code == status, response.text
    body = response.json()
    assert not schema_errors("ErrorResponse", body), body
    assert body["error"]["code"] == code
    return body["error"]


# ---------------------------------------------------------------- health

def test_health_reports_degraded_when_there_is_no_engine(client_no_engine):
    response = client_no_engine.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"schema_version": "0.5.0", "status": "degraded", "engine": None}
    assert not schema_errors("HealthResponse", response.json())


def test_health_reports_ok_when_stockfish_is_running(client):
    body = client.get("/v1/health").json()
    assert not schema_errors("HealthResponse", body)
    if client.app.state.pool is None:
        assert body == {"schema_version": "0.5.0", "status": "degraded", "engine": None}
    else:
        assert body["status"] == "ok"
        assert body["engine"] == {"name": "Stockfish", "version": "17.1"}


# ---------------------------------------------------------------- successful responses

@pytest.mark.parametrize("path", sorted(RESPONSE_SCHEMA))
def test_rules_endpoints_answer_200_with_a_schema_valid_body(client, path):
    response = client.post(path, json=VALID[path])
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert not schema_errors(RESPONSE_SCHEMA[path], body)
    assert body["schema_version"] == "0.5.0"


def test_http_responses_equal_the_handler_output(client):
    from chess_service.handlers.position import describe
    request = {"position": {"start_fen": EDGE_FENS["middlegame"], "moves": []}, "include": {"pieces": True}}
    assert client.post("/v1/position", json=request).json() == describe(request)


def test_illegal_chess_inside_a_valid_request_is_a_200(client):
    illegal = client.post("/v1/move", json={"position": START, "move": "e2e5"})
    assert illegal.status_code == 200 and illegal.json()["legal"] is False
    false_claim = client.post("/v1/verify", json={"position": START, "claims": [
        {"id": "a", "type": "legal_move", "move": "e2e5"}]})
    assert false_claim.status_code == 200 and false_claim.json()["results"][0]["verdict"] == "refuted"


# ---------------------------------------------------------------- malformed requests

@pytest.mark.parametrize("path", POST_PATHS)
@pytest.mark.parametrize("raw", [b"{not json", b"[1, 2", b"\xff\xfe", b'{"position": }'])
def test_malformed_json_is_a_400(client, path, raw):
    response = client.post(path, content=raw, headers={"Content-Type": "application/json"})
    assert error(response, 400, "invalid_request")["message"] == "Body is not valid JSON"


@pytest.mark.parametrize("path", POST_PATHS)
@pytest.mark.parametrize("body", [b"", b"{}", b"[]", b"null", b'"text"', b"7"])
def test_json_that_is_not_a_request_object_is_a_422(client, path, body):
    response = client.post(path, content=body, headers={"Content-Type": "application/json"})
    details = error(response, 422, "invalid_request")["details"]
    assert 1 <= len(details["problems"]) <= 10


@pytest.mark.parametrize("path", POST_PATHS)
def test_unknown_fields_are_rejected(client, path):
    response = client.post(path, json={**VALID[path], "surprise": 1})
    message = error(response, 422, "invalid_request")["message"]
    assert "surprise" in message and "Additional properties" in message


@pytest.mark.parametrize("path, body, fragment", [
    ("/v1/position", {"position": {"moves": [], "fen": chess.STARTING_FEN}}, "Additional properties"),
    ("/v1/position", {"position": {}}, "'moves' is a required property"),
    ("/v1/position", {"position": {"moves": "e2e4"}}, "is not of type 'array'"),
    ("/v1/position", {"position": {"moves": ["e2-e4"]}}, "does not match"),
    ("/v1/position", {"position": {"moves": ["E2E4"]}}, "does not match"),
    ("/v1/position", {"position": START, "include": {"pieces": "yes"}}, "is not of type 'boolean'"),
    ("/v1/position", {"position": START, "include": {"threats": True}}, "Additional properties"),
    ("/v1/position", {"position": {"start_fen": None, "moves": []}}, "is not of type 'string'"),
    ("/v1/move", {"position": START}, "'move' is a required property"),
    ("/v1/move", {"position": START, "move": "e2e4", "notation": "lan"}, "is not one of"),
    ("/v1/move", {"position": START, "move": 5}, "is not of type 'string'"),
    ("/v1/game", {"pgn": ""}, "non-empty"),
    ("/v1/game", {}, "'pgn' is a required property"),
    ("/v1/analyze", {"position": START, "limits": {"depth": 0}}, "less than the minimum"),
    ("/v1/analyze", {"position": START, "limits": {"depth": 41}}, "greater than the maximum"),
    ("/v1/analyze", {"position": START, "limits": {"multipv": 6}}, "greater than the maximum"),
    ("/v1/analyze", {"position": START, "limits": {"threads": 8}}, "Additional properties"),
    ("/v1/compare", {"position": START, "moves": []}, "non-empty"),
    ("/v1/compare", {"position": START, "moves": ["a2a3"] * 6}, "too long"),
    ("/v1/compare", {"position": START}, "'moves' is a required property"),
    ("/v1/verify", {"position": START, "claims": []}, "non-empty"),
    ("/v1/verify", {"position": START, "claims": [{"id": "a", "type": "legal_move"}]}, "is not valid under any"),
    ("/v1/verify", {"position": START, "claims": [{"id": "a", "type": "telepathy"}]}, "is not valid under any"),
    ("/v1/verify", {"position": START, "claims": [{"id": "a", "type": "piece_on", "square": "z9",
                                                   "piece_type": "king", "color": "white"}]}, "is not valid under any"),
    ("/v1/verify", {"position": START, "claims": [{"id": str(i), "type": "in_check", "color": "white"}
                                                  for i in range(21)]}, "too long"),
])
def test_schema_violations_are_422_invalid_request(client, path, body, fragment):
    response = client.post(path, json=body)
    problems = error(response, 422, "invalid_request")["details"]["problems"]
    assert any(fragment in problem for problem in problems), problems


def test_a_trailing_newline_does_not_slip_through_a_pattern(client):
    """JSON Schema `$` means end of string. Python's `$` would accept "e2e4\\n"."""
    for bad in ("e2e4\n", "e2e4 ", " e2e4", "e2e4\r\n"):
        response = client.post("/v1/position", json={"position": {"moves": [bad]}})
        assert "does not match" in error(response, 422, "invalid_request")["message"]
    square = client.post("/v1/verify", json={"position": START, "claims": [
        {"id": "a", "type": "hanging", "square": "e4\n"}]})
    error(square, 422, "invalid_request")


# ---------------------------------------------------------------- 422 from the handlers

def test_bad_positions_and_pgns_are_422_with_their_own_codes(client):
    bad_fen = client.post("/v1/position", json={"position": {"start_fen": "not a fen", "moves": []}})
    assert error(bad_fen, 422, "invalid_fen")["message"].startswith("Invalid start_fen")
    impossible = client.post("/v1/move", json={"position": {"start_fen": "8/8/8/8/8/8/8/8 w - - 0 1", "moves": []},
                                               "move": "e2e4"})
    error(impossible, 422, "invalid_fen")
    history = client.post("/v1/verify", json={"position": {"moves": ["e2e4", "e7e5", "e4e5"]},
                                              "claims": VALID["/v1/verify"]["claims"]})
    assert error(history, 422, "illegal_move_in_history")["details"] == {"index": 2, "move": "e4e5"}
    pgn = client.post("/v1/game", json={"pgn": "1. e4 e5 2. Ke3 *"})
    assert "illegal san" in error(pgn, 422, "invalid_pgn")["message"]


# ---------------------------------------------------------------- engine endpoints and validation order

def test_engine_endpoints_answer_503_when_there_is_no_engine(client_no_engine):
    for path in ("/v1/analyze", "/v1/compare"):
        response = client_no_engine.post(path, json=VALID[path])
        assert "engine" in error(response, 503, "engine_unavailable")["message"].lower()
    with_limits = client_no_engine.post("/v1/analyze", json={"position": START, "limits": {"depth": 12, "multipv": 3}})
    error(with_limits, 503, "engine_unavailable")


@pytest.mark.parametrize("path", ["/v1/analyze", "/v1/compare"])
def test_validation_comes_before_the_engine(client_no_engine, path):
    """Order: JSON (400), schema (422), position (422), then the engine (503)."""
    client = client_no_engine
    extra = {"moves": ["e2e4"]} if path == "/v1/compare" else {}
    not_json = client.post(path, content=b"{", headers={"Content-Type": "application/json"})
    error(not_json, 400, "invalid_request")
    bad_schema = client.post(path, json={"position": {"moves": ["not-a-move"]}, **extra})
    error(bad_schema, 422, "invalid_request")
    bad_fen = client.post(path, json={"position": {"start_fen": "not a fen", "moves": []}, **extra})
    error(bad_fen, 422, "invalid_fen")
    bad_history = client.post(path, json={"position": {"moves": ["e2e4", "e7e5", "e4e5"]}, **extra})
    error(bad_history, 422, "illegal_move_in_history")
    both = client.post(path, json={"position": {"start_fen": "not a fen", "moves": []}, "limits": {"depth": 99}, **extra})
    error(both, 422, "invalid_request")
    error(client.post(path, json={"position": START, **extra}), 503, "engine_unavailable")


def test_compare_checks_what_the_rules_can_check_before_the_engine(client_no_engine):
    client = client_no_engine
    illegal = client.post("/v1/compare", json={"position": START, "moves": ["e2e4", "e2e5"]})
    err = error(illegal, 422, "invalid_request")
    assert err["details"] == {"move": "e2e5"} and "not legal here" in err["message"]
    not_a_move = client.post("/v1/compare", json={"position": START, "moves": ["a1a1"]})
    assert error(not_a_move, 422, "invalid_request")["details"] == {"move": "a1a1"}
    over = client.post("/v1/compare", json={"position": {"start_fen": EDGE_FENS["stalemate"], "moves": []},
                                            "moves": ["h8h7"]})
    assert error(over, 422, "invalid_request")["message"] == "Cannot compare moves: the game is over."


def test_engine_backed_claims_are_unverifiable_not_503_without_engine(client_no_engine):
    response = client_no_engine.post("/v1/verify", json={
        "position": {"moves": ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5", "g8f6"]},
        "limits": {"depth": 16},
        "claims": [
            {"id": "mate", "type": "mate_in", "moves": 1, "winner": "white"},
            {"id": "best", "type": "best_move", "move": "h5f7"},
            {"id": "better", "type": "better_than", "move": "h5f7", "than": "a2a3"},
            {"id": "line", "type": "legal_line", "moves": ["h5f7", "e8e7"]},
            {"id": "legal", "type": "legal_move", "move": "h5f7"},
        ]})
    assert response.status_code == 200
    body = response.json()
    assert not schema_errors("VerifyResponse", body)
    assert [(r["id"], r["verdict"]) for r in body["results"]] == [
        ("mate", "unverifiable"), ("best", "unverifiable"), ("better", "unverifiable"),
        ("line", "refuted"), ("legal", "supported")]
    assert all(r["reason"] == "engine unavailable" for r in body["results"][:3])


def test_analyze_returns_real_stockfish_when_available(client):
    if client.app.state.pool is None:
        pytest.skip("Stockfish not available")
    response = client.post("/v1/analyze", json={"position": START, "limits": {"depth": 8, "multipv": 3}})
    assert response.status_code == 200, response.text
    body = response.json()
    assert not schema_errors("AnalyzeResponse", body)
    assert body["analysis"]["engine"] == {"name": "Stockfish", "version": "17.1"}
    assert len(body["analysis"]["candidates"]) == 3
    assert [c["rank"] for c in body["analysis"]["candidates"]] == [1, 2, 3]


# ---------------------------------------------------------------- unknown paths and methods

@pytest.mark.parametrize("method, path", [("GET", "/"), ("GET", "/v1"), ("GET", "/v1/nothing"), ("POST", "/v1/nothing"),
                                          ("POST", "/v2/position"), ("GET", "/docs"), ("GET", "/openapi.json")])
def test_unknown_paths_are_404_in_the_contract_error_shape(client, method, path):
    response = client.request(method, path, json={} if method == "POST" else None)
    assert error(response, 404, "invalid_request")["message"] == f"No endpoint {path}"


@pytest.mark.parametrize("method, path", [("GET", "/v1/position"), ("POST", "/v1/health"), ("PUT", "/v1/move"),
                                          ("DELETE", "/v1/game")])
def test_wrong_method_is_405_in_the_contract_error_shape(client, method, path):
    response = client.request(method, path)
    error(response, 405, "invalid_request")
    assert "allow" in response.headers


def test_an_unexpected_failure_is_a_500_in_the_contract_error_shape(monkeypatch):
    def broken(request: dict, pool) -> dict:
        raise RuntimeError("secret detail")

    monkeypatch.setitem(app_module.POST_ROUTES, "/v1/position", ("PositionRequest", broken))
    with TestClient(create_app(Settings(stockfish_path=None)), raise_server_exceptions=False) as failing:
        response = failing.post("/v1/position", json=VALID["/v1/position"], headers={"Origin": "http://localhost:5173"})
        assert error(response, 500, "internal")["message"] == "Internal error"
        assert "secret" not in response.text
        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


# ---------------------------------------------------------------- CORS

WEB = "http://localhost:5173"


def test_cors_preflight_from_the_web_app(client):
    response = client.options("/v1/position", headers={
        "Origin": WEB, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == WEB
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("origin", [WEB, "http://127.0.0.1:5173", "http://localhost:5174", "http://localhost:4173"])
def test_local_origins_are_allowed_on_any_port(client, origin):
    response = client.post("/v1/position", json=VALID["/v1/position"], headers={"Origin": origin})
    assert response.status_code == 200 and response.headers["access-control-allow-origin"] == origin
    assert client.get("/v1/health", headers={"Origin": origin}).headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["https://example.com", "http://localhost.evil.com", "http://evil.com:5173",
                                    "http://localhost:5173.evil.com", "null"])
def test_other_origins_get_no_cors_headers(client, origin):
    response = client.post("/v1/position", json=VALID["/v1/position"], headers={"Origin": origin})
    assert response.status_code == 200  # CORS is enforced by the browser, not the server
    assert "access-control-allow-origin" not in response.headers
    preflight = client.options("/v1/position", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 400 and "access-control-allow-origin" not in preflight.headers


def test_error_responses_carry_cors_headers_too(client_no_engine):
    """Otherwise the browser hides the error body from the web app."""
    client = client_no_engine
    headers = {"Origin": WEB}
    for response in (
        client.post("/v1/analyze", json=VALID["/v1/analyze"], headers=headers),                 # 503
        client.post("/v1/position", json={"position": {}}, headers=headers),                    # 422
        client.post("/v1/position", content=b"{", headers={**headers, "Content-Type": "application/json"}),  # 400
        client.get("/v1/nothing", headers=headers),                                             # 404
    ):
        assert response.status_code >= 400
        assert response.headers["access-control-allow-origin"] == WEB


def test_cors_origins_can_be_configured():
    with TestClient(create_app(Settings(cors_origins=("https://think64.example",), stockfish_path=None))) as only:
        allowed = only.get("/v1/health", headers={"Origin": "https://think64.example"})
        assert allowed.headers["access-control-allow-origin"] == "https://think64.example"
        assert "access-control-allow-origin" not in only.get("/v1/health", headers={"Origin": WEB}).headers
    with TestClient(create_app(Settings(cors_origins=("*",), stockfish_path=None))) as anyone:
        assert anyone.get("/v1/health", headers={"Origin": "https://example.com"}).headers["access-control-allow-origin"] == "*"


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("CHESS_PORT", "9000")
    monkeypatch.setenv("CHESS_HOST", "0.0.0.0")
    monkeypatch.setenv("CHESS_CORS_ORIGINS", "http://a.example, http://b.example,")
    monkeypatch.setenv("STOCKFISH_PATH", "")
    settings = Settings.from_env()
    assert (settings.host, settings.port) == ("0.0.0.0", 9000)
    assert settings.cors_origins == ("http://a.example", "http://b.example")
    assert Settings().port == 8064 and Settings().host == "127.0.0.1"


# ---------------------------------------------------------------- contract version

def test_service_version_matches_the_contract_file(client):
    from chess_service import SCHEMA_VERSION
    from tests.support import contract_schema
    assert SCHEMA_VERSION == contract_schema.SPEC["info"]["version"] == "0.5.0"


def test_startup_fails_if_the_contract_file_has_another_version(tmp_path):
    from tests.support import CONTRACT_DIR
    other = tmp_path / "openapi.yaml"
    other.write_text((CONTRACT_DIR / "openapi.yaml").read_text().replace("version: 0.5.0", "version: 0.6.0", 1))
    with pytest.raises(RuntimeError, match="0.5.0"):
        create_app(Settings(contract_path=other))


def test_large_and_unicode_bodies(client):
    comment = "ход конём ♞ " * 2000
    response = client.post("/v1/game", content=json.dumps({"pgn": f"1. e4 {{{comment}}} e5 *"}).encode(),
                           headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    assert response.json()["nodes"][0]["comment"] == comment.strip()

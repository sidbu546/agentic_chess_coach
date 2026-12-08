"""Mock chess truth service for Person 2 to build against.

    python mock/server.py            # http://localhost:8064
    python mock/server.py --port 9000

What it does
- Validates every request body against openapi.yaml and answers 422 if it does not
  match, so contract mistakes surface on day one.
- Rules endpoints (/v1/position, /v1/move, /v1/game) are computed live with
  python-chess, so any position works.
- Engine endpoints (/v1/analyze, /v1/compare, /v1/verify) return the matching
  example from examples/ when the request matches one (limits ignored). Otherwise
  they return clearly fake engine data (engine name "mock", every score 0), and
  engine-backed claims come back "unverifiable".
- Every response has an X-Mock-Source header: fixture, live or fake.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import chessref as ref  # noqa: E402

try:
    import schema as contract  # tools/schema.py: needs pyyaml + jsonschema
except ImportError:  # validation is optional; the mock still runs without it
    contract = None

MOCK_ENGINE = {"name": "mock", "version": ref.SCHEMA_VERSION}
REQUEST_SCHEMA = {"/v1/position": "PositionRequest", "/v1/move": "MoveRequest", "/v1/analyze": "AnalyzeRequest",
                  "/v1/compare": "CompareRequest", "/v1/review-move": "ReviewMoveRequest",
                  "/v1/analyze-threats": "AnalyzeThreatsRequest",
                  "/v1/analyze-tactics": "AnalyzeTacticsRequest",
                  "/v1/analyze-strategy": "AnalyzeStrategyRequest",
                  "/v1/analyze-endgame": "AnalyzeEndgameRequest",
                  "/v1/opening-context": "OpeningContextRequest",
                  "/v1/endgame-context": "EndgameContextRequest",
                  "/v1/tablebase-probe": "TablebaseProbeRequest",
                  "/v1/verify": "VerifyRequest", "/v1/game": "GameRequest"}


def key(path: str, body: dict | None) -> str:
    body = dict(body or {})
    body.pop("limits", None)
    if "position" in body:
        p = dict(body["position"])
        if p.get("start_fen") in (None, ref.STARTPOS):
            p.pop("start_fen", None)
        p.setdefault("moves", [])
        body["position"] = p
    return path + " " + json.dumps(body, sort_keys=True)


FIXTURES = {}
for f in sorted((ROOT / "examples").glob("*.json")):
    ex = json.loads(f.read_text())
    if ex["status"] == 200 and ex["path"] in (
        "/v1/analyze", "/v1/compare", "/v1/verify", "/v1/review-move",
        "/v1/analyze-threats", "/v1/analyze-tactics", "/v1/analyze-strategy",
        "/v1/analyze-endgame",
        "/v1/opening-context", "/v1/endgame-context", "/v1/tablebase-probe",
    ):
        FIXTURES[key(ex["path"], ex["request"])] = ex["response"]


# ---------------------------------------------------------------- fake engine data

def _fake_order(board):
    def rank(m):
        return (not board.is_capture(m), not board.gives_check(m), m.uci())
    return sorted(board.legal_moves, key=rank)


def fake_analyze(req):
    board = ref.build_board(req["position"])
    multipv = (req.get("limits") or {}).get("multipv", 3)
    cands = []
    if not board.is_game_over():
        for i, mv in enumerate(_fake_order(board)[:multipv], start=1):
            m = ref.move_obj(board, mv)
            cands.append({"rank": i, "move": m, "score": {"type": "cp", "value": 0, "pov": "white"},
                          "pv": [m], "depth": 1})
    return {"schema_version": ref.SCHEMA_VERSION, "position": ref.position(board), "status": ref.status(board),
            "analysis": {"engine": MOCK_ENGINE, "depth": 1, "nodes": 0, "time_ms": 0, "multipv": multipv,
                         "candidates": cands}}


def fake_compare(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot compare moves: the game is over.")
    for uci in req["moves"]:
        if ref.chess.Move.from_uci(uci) not in board.legal_moves:
            raise ref.ContractError("invalid_request", f"{uci} is not legal here", details={"move": uci})
    zero = {"type": "cp", "value": 0, "pov": "white"}
    first = ref.move_obj(board, _fake_order(board)[0])
    lines = []
    for uci in req["moves"]:
        m = ref.move_obj(board, ref.chess.Move.from_uci(uci))
        lines.append({"move": m, "score": zero, "pv": [m], "loss_cp": 0, "is_best": uci == first["uci"],
                      "differences": []})
    return {"schema_version": ref.SCHEMA_VERSION, "position": ref.position(board),
            "best": {"rank": 1, "move": first, "score": zero, "pv": [first], "depth": 1}, "lines": lines}


def fake_verify(req):
    return ref.verify(req, None)  # rules claims are real, engine claims come back unverifiable


def fake_review_move(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot review a move: the game is over.")
    uci = req["move"]
    mv = ref.chess.Move.from_uci(uci)
    if mv not in board.legal_moves:
        raise ref.ContractError("invalid_request", f"{uci} is not legal here", details={"move": uci})
    zero = {"type": "cp", "value": 0, "pov": "white"}
    order = _fake_order(board)
    best = ref.move_obj(board, order[0])
    reviewed = ref.move_obj(board, mv)
    is_best = uci == best["uci"]
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "position": ref.position(board),
        "status": ref.status(board),
        "reviewed_move": reviewed,
        "best_move": best,
        "verdict": "BEST" if is_best else "EFFECTIVELY_EQUAL",
        "gap": {
            "expected_delta": 0.0,
            "epsilon": 0.015,
            "delta": 0.10,
            "best_score": zero,
            "reviewed_score": zero,
        },
        "explanation": {"mode": "NONE", "anchor": None},
        "refutation_line": None,
        "forcedness": "UNKNOWN",
        "searches": [{
            "id": "mock_discovery",
            "role": "discovery",
            "engine": MOCK_ENGINE,
            "budget_name": "review_move",
            "nodes": 0,
            "depth": 1,
            "time_ms": 0,
            "multipv": 1,
            "truncated": False,
            "from_cache": False,
        }],
        "policy": {
            "budget_name": "review_move",
            "nodes": 150000,
            "epsilon": 0.015,
            "delta": 0.10,
            "severity": "lichess_logistic",
        },
    }


def fake_analyze_threats(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot analyze threats: the game is over.")
    objective = req.get("objective") or "immediate_opportunities"
    prefix = []
    if objective == "after_move":
        uci = req.get("proposed_move")
        if not uci:
            raise ref.ContractError("invalid_request", "after_move requires proposed_move (UCI)")
        mv = ref.chess.Move.from_uci(uci)
        if mv not in board.legal_moves:
            raise ref.ContractError("invalid_request", f"{uci} is not legal here", details={"move": uci})
        prefix = [ref.move_obj(board, mv)]
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "objective": objective,
        "position": ref.position(board),
        "status": ref.status(board),
        "analysis_position_prefix": prefix,
        "threats": [{
            "id": "mock-threat",
            "status": "no_concrete_threat",
            "severity": "no_concrete_threat_established",
            "note": "Mock threat analysis; use the real chess service for Stockfish-backed evidence.",
            "defenses_investigated": [],
        }],
        "budget": {
            "name": "threat_analysis",
            "nodes_budget": 80000,
            "nodes_used": 0,
            "engine_calls": 0,
            "max_engine_calls": 8,
            "max_candidates": 5,
            "max_defenses": 4,
            "exhausted": False,
            "notes": ["mock"],
        },
        "notes": ["Mock engine: threat findings are placeholders."],
        "semantics": {
            "attack": "Geometric or legal attacking relationship; not proof of material loss.",
            "potential_threat": "Candidate requiring investigation.",
            "concrete_threat": "Investigated opportunity with supported adverse consequence vs examined defenses.",
            "forcing_move": "Constrains replies (checks/captures are candidates, not automatic).",
            "consequence_vs_sampled_defenses": "Held against examined replies — not mathematically forced.",
            "hypothetical_pass": "Not used. opponent_pressure = in-check + hanging own pieces only.",
        },
        "searches": [],
    }


def fake_analyze_tactics(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot analyze tactics: the game is over.")
    objective = req.get("objective") or "identify_mechanisms"
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "objective": objective,
        "position": ref.position(board),
        "status": ref.status(board),
        "candidate_move": None,
        "comparison_move": None,
        "mechanism_hypothesis": req.get("mechanism_hypothesis"),
        "mechanisms": [{
            "id": "mock-mech",
            "kind": "hanging_capture",
            "evidence_level": "unresolved",
            "hypothesis": "Mock tactical mechanism placeholder",
            "relationships": [],
            "note": "Mock engine; use the real chess service for Stockfish-backed mechanism evidence.",
            "forcedness_claim": "none",
        }],
        "contrast": None,
        "budget": {
            "name": "tactical_mechanism",
            "nodes_budget": 80000,
            "nodes_used": 0,
            "engine_calls": 0,
            "max_engine_calls": 10,
            "max_candidates": 4,
            "max_defenses": 4,
            "max_hypotheses": 4,
            "exhausted": False,
            "notes": ["mock"],
        },
        "searches": [],
        "notes": ["Mock engine: mechanism findings are placeholders."],
        "semantics": {
            "evidence_levels": ["geometric_detected", "unresolved"],
            "forcedness": "none claimed",
        },
    }


# ---------------------------------------------------------------- routing

LIVE = {"/v1/position": ref.describe, "/v1/move": ref.play, "/v1/game": ref.game}
def fake_analyze_strategy(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot analyze strategy: the game is over.")
    objective = req.get("objective") or "assess_opportunities"
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "objective": objective,
        "position": ref.position(board),
        "status": ref.status(board),
        "candidate_move": None,
        "comparison_move": None,
        "strategic_hypothesis": req.get("strategic_hypothesis"),
        "positional_facts": {"structure": {}, "note": "mock"},
        "opportunities": [{
            "id": "mock-opp",
            "kind": "open_file",
            "hypothesis": "Mock strategic opportunity placeholder",
            "evidence_level": "unresolved",
        }],
        "plans": [{
            "id": "mock-plan",
            "strategic_objective": "unresolved",
            "hypothesis": "Mock plan placeholder",
            "evidence_level": "unresolved",
            "forcedness_claim": "none",
        }],
        "budget": {
            "name": "strategic_reasoning",
            "nodes_budget": 80000,
            "nodes_used": 0,
            "engine_calls": 0,
            "max_engine_calls": 10,
            "max_candidates": 4,
            "max_defenses": 3,
            "max_hypotheses": 4,
            "exhausted": False,
            "notes": ["mock"],
        },
        "searches": [],
        "notes": ["Mock engine: strategic findings are placeholders."],
        "semantics": {
            "positional_fact": "Mechanically established board feature.",
            "forcedness": "none claimed",
        },
    }


def fake_analyze_endgame(req):
    board = ref.build_board(req["position"])
    if board.is_game_over():
        raise ref.ContractError("invalid_request", "Cannot investigate endgame: the game is over.")
    objective = req.get("objective") or "assess_conversion"
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "objective": objective,
        "position": ref.position(board),
        "status": ref.status(board),
        "endgame_configuration": {"piece_count": len(board.piece_map()), "note": "mock"},
        "applicable_concepts": [],
        "hypotheses": [{
            "id": "mock-hyp",
            "strategic_objective": "improve_king_activity",
            "investigation_status": "unresolved",
            "note": "Mock hypothesis placeholder",
        }],
        "plans": [],
        "competing_objectives": [],
        "milestones": None,
        "defensive_resources": None,
        "fortress_hypothesis": None,
        "transition": None,
        "tablebase_evidence": {"root": None, "note": "mock: no tablebase"},
        "engine_viability_summary": {"note": "mock"},
        "support_status": "unresolved",
        "disconfirming_observations": [],
        "unresolved_questions": ["Mock engine: use the real chess-engine for investigation."],
        "budget": {
            "name": "endgame_investigation",
            "nodes_budget": 80000,
            "nodes_used": 0,
            "engine_calls": 0,
            "max_engine_calls": 10,
            "max_candidates": 5,
            "max_defenses": 4,
            "max_hypotheses": 4,
            "exhausted": False,
            "notes": ["mock"],
        },
        "computational": {"skill_invocations": 0, "tablebase_probes": 0},
        "provenance": {"skill": "endgame_investigation", "phase": "8D"},
        "search_scope_limitations": ["mock"],
        "notes": ["Mock engine: endgame investigation findings are placeholders."],
        "semantics": {
            "fortress": "hypothesis_only",
            "transition": "resulting_position_independent",
        },
    }


ENGINE = {"/v1/analyze": fake_analyze, "/v1/compare": fake_compare, "/v1/verify": fake_verify,
          "/v1/review-move": fake_review_move, "/v1/analyze-threats": fake_analyze_threats,
          "/v1/analyze-tactics": fake_analyze_tactics, "/v1/analyze-strategy": fake_analyze_strategy,
          "/v1/analyze-endgame": fake_analyze_endgame}


def fake_tablebase_probe(req: dict) -> dict:
    """Unavailable tablebase placeholder (mock installs no Syzygy files)."""
    board = ref.build_board(req["position"])
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "position": {
            "start_fen": (req.get("position") or {}).get("start_fen") or ref.STARTPOS,
            "moves": list((req.get("position") or {}).get("moves") or []),
            "fen": board.fen(),
            "piece_count": len(board.piece_map()),
            "material_key": "mock",
        },
        "game_status": ref.status(board),
        "history": {"has_move_list": bool((req.get("position") or {}).get("moves")), "note": "mock"},
        "eligibility": {
            "geometrically_valid": True,
            "piece_count": len(board.piece_map()),
            "eligible_for_probe": len(board.piece_map()) <= 7 and not board.castling_rights,
            "reasons": ["mock eligibility"],
        },
        "coverage": {"status": "not_configured", "detail": "mock"},
        "probe_status": "provider_unavailable",
        "provider": "none",
        "raw_outcome": {"wdl": None, "dtz": None, "precise_dtz": None, "dtm": None, "category": None, "dtz_rounded": None},
        "normalized_outcome": {
            "outcome_class": "unavailable",
            "perspective": "side_to_move",
            "claim_license": "unavailable",
            "notes": ["Mock tablebase-probe: configure CHESS_SYZYGY_PATH or CHESS_TABLEBASE_REMOTE on the real service."],
        },
        "perspective": {
            "provider": "side_to_move",
            "side_to_move": "white" if board.turn == ref.chess.WHITE else "black",
        },
        "metrics_available": {"wdl": False, "dtz": False, "precise_dtz": False, "dtm": False},
        "clock": {"halfmove_clock": board.halfmove_clock, "actual_clock_interpretation": "unresolved"},
        "moves": [],
        "completeness": "none",
        "unique_winning_move": None,
        "provenance": {"providers_attempted": ["mock"], "mock": True},
        "limitations": ["Mock has no local/remote tablebases."],
        "failure": "provider_unavailable",
        "meta": {"stockfish_searches": 0, "llm_calls": 0, "timing_ms": 0, "mock": True},
    }


def fake_endgame_context(req: dict) -> dict:
    """Minimal valid endgame-context payload (mock has no technique library)."""
    projection = req.get("projection") or "position_technique"
    prompt = {
        "schema": "endgame_context_prompt_v8b",
        "projection": projection,
        "uncertainty": ["Mock endgame-context: use the real chess-engine for technique intelligence."],
        "notes": ["Deterministic mock placeholder; not tablebase analysis."],
    }
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "package": {"schema": "endgame_context_v8b", "projection": projection, "mock": True},
        "prompt_context": prompt,
        "prompt_text": f"Endgame evidence (mock): projection={projection}",
        "meta": {
            "llm_calls": 0,
            "stockfish_searches": 0,
            "timing_ms": 0,
            "projection": projection,
            "mock": True,
        },
    }


def fake_opening_context(req: dict) -> dict:
    """Minimal valid opening-context payload (mock has no catalog graph)."""
    q = req.get("opening_query") or req.get("question") or "unknown opening"
    projection = req.get("projection") or "general_opening_explanation"
    path = req.get("execution_path") or "conceptual_synthesis"
    prompt = {
        "schema": "opening_prompt_context_v7c",
        "path": path,
        "projection": projection,
        "identity": {"status": "unknown", "coverage": "outside_catalog_coverage", "exact": [], "last_historical": None},
        "family_ids": [],
        "concepts": [],
        "uncertainty": ["Mock opening-context: use the real chess-engine service for catalog-backed answers."],
        "notes": ["Deterministic mock placeholder; not engine analysis."],
        "serialized_bytes": 0,
    }
    package = {
        "schema": "conceptual_opening_context_v7b",
        "projection": projection,
        "identity": prompt["identity"],
        "concepts": [],
        "uncertainty": prompt["uncertainty"],
        "llm_calls": 0,
        "stockfish_searches": 0,
    }
    direct = None
    if path == "direct_lookup" or projection == "opening_identification":
        direct = (
            f"Mock identity response for {q!r}: the mock has no opening catalog. "
            "Connect CHESS_API_URL to the real chess-engine for named openings."
        )
    return {
        "schema_version": ref.SCHEMA_VERSION,
        "package": package,
        "prompt_context": prompt,
        "prompt_text": f"Opening evidence (mock): query={q}",
        "direct_answer": direct,
        "name_resolution": None,
        "meta": {
            "llm_calls": 0,
            "stockfish_searches": 0,
            "timing_ms": 0,
            "projection": projection,
            "execution_path": path,
            "needs_live_investigation": False,
            "explorer_used": False,
            "explorer_deferred": True,
            "mock": True,
        },
    }


def handle(path: str, body: dict) -> tuple[int, dict, str]:
    if contract is not None and path in REQUEST_SCHEMA:
        problems = contract.errors(REQUEST_SCHEMA[path], body)
        if problems:
            return 422, {"error": {"code": "invalid_request", "message": problems[0],
                                   "details": {"problems": problems[:10]}}}, "live"
    try:
        if path == "/v1/tablebase-probe":
            hit = FIXTURES.get(key(path, body))
            if hit is not None:
                return 200, hit, "fixture"
            return 200, fake_tablebase_probe(body), "fake"
        if path == "/v1/opening-context":
            hit = FIXTURES.get(key(path, body))
            if hit is not None:
                return 200, hit, "fixture"
            return 200, fake_opening_context(body), "fake"
        if path == "/v1/endgame-context":
            hit = FIXTURES.get(key(path, body))
            if hit is not None:
                return 200, hit, "fixture"
            return 200, fake_endgame_context(body), "fake"
        if path in LIVE:
            return 200, LIVE[path](body), "live"
        if path in ENGINE:
            ref.build_board(body["position"])  # same errors as the real service for bad positions
            hit = FIXTURES.get(key(path, body))
            if hit is not None:
                return 200, hit, "fixture"
            return 200, ENGINE[path](body), "fake"
    except ref.ContractError as exc:
        return exc.status, exc.body(), "live"
    return 404, {"error": {"code": "invalid_request", "message": f"No endpoint {path}"}}, "live"


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, source):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "X-Mock-Source")
        self.send_header("X-Mock-Source", source)
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):  # CORS preflight for the browser app
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        if self.path == "/v1/health":
            return self._send(200, {"schema_version": ref.SCHEMA_VERSION, "status": "ok", "engine": MOCK_ENGINE}, "live")
        self._send(404, {"error": {"code": "invalid_request", "message": f"No endpoint {self.path}"}}, "live")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": {"code": "invalid_request", "message": "Body is not valid JSON"}}, "live")
        try:
            status, out, source = handle(self.path, body)
        except Exception as exc:  # never crash the dev server
            status, out, source = 500, {"error": {"code": "internal", "message": str(exc)}}, "live"
        self._send(status, out, source)

    def log_message(self, fmt, *args):
        sys.stderr.write("mock  %s\n" % (fmt % args))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8064)
    a = ap.parse_args()
    print(f"Think64 mock on http://{a.host}:{a.port}  ({len(FIXTURES)} engine fixtures, "
          f"request validation {'on' if contract is not None else 'off: pip install pyyaml jsonschema'})")
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

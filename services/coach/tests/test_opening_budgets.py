"""Opening-mode skill budgets and Path B escalation gates."""
from __future__ import annotations

import asyncio

from coach.investigation import InvestigationState
from coach.opening_intent import route_opening_intent
from coach.tools import ChessTools


class _DummyClient:
    pass


def _tools(path: str, max_skills: int) -> ChessTools:
    return ChessTools(
        _DummyClient(),  # type: ignore[arg-type]
        position={"moves": []},
        fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        limits={"depth": 12},
        engine_real=False,
        opening_path=path,
        opening_max_skill_calls=max_skills,
    )


def test_path_b_blocks_skills_without_escalation():
    tools = _tools("conceptual_synthesis", 0)
    out = asyncio.run(tools.run("review_move", {"move": "e4"}))
    assert "error" in out
    assert "forbids engine skill" in out["error"] or "escalation" in out["error"].lower()
    assert tools.investigation.opening_skill_calls == 0


def test_path_b_escalation_budget_allows_then_exhausts():
    tools = _tools("conceptual_synthesis", 1)
    assert tools._opening_skill_gate("review_move") is None
    tools.investigation.record_opening_skill("review_move")
    assert tools.investigation.opening_skill_calls == 1
    blocked = tools._opening_skill_gate("analyze_position")
    assert blocked is not None
    assert "exhausted" in blocked["error"].lower()
    out = asyncio.run(tools.run("analyze_position", {"multipv": 1}))
    assert "error" in out
    assert "exhausted" in out["error"].lower()


def test_hybrid_soundness_routes_to_investigation():
    r = route_opening_intent(
        "In the French Advance, is the ...f6 pawn break tactically sound here?",
        ply_count=10,
    )
    assert r.path == "active_investigation"
    assert r.allow_engine_tools is True
    assert r.max_skill_calls >= 1


def test_ordinary_idea_stays_path_b():
    r = route_opening_intent("What is the idea of the Italian Game?", ply_count=6)
    assert r.path == "conceptual_synthesis"
    assert r.allow_engine_tools is False
    assert r.max_skill_calls == 0


def test_opening_skill_allowed_matrix():
    s = InvestigationState(question="q", fen="x")
    s.opening_path = "direct_lookup"
    s.opening_max_skill_calls = 2
    assert s.opening_skill_allowed() is False
    s.opening_path = "conceptual_synthesis"
    s.opening_max_skill_calls = 0
    assert s.opening_skill_allowed() is False
    s.opening_max_skill_calls = 1
    assert s.opening_skill_allowed() is True
    s.record_opening_skill("review_move")
    assert s.opening_skill_allowed() is False

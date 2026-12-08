"""Endgame-mode skill budgets, escalation, and TB cache reuse."""
from __future__ import annotations

import asyncio

from coach.investigation import InvestigationState
from coach.tools import ChessTools


class _DummyClient:
    async def endgame_context(self, body):
        return {
            "prompt_text": "eg",
            "prompt_context": {},
            "package": {"probe_budget": {"used": 0}},
            "meta": {"stockfish_searches": 0, "llm_calls": 0},
        }

    async def tablebase_probe(self, body):
        return {
            "probe_status": "provider_unavailable",
            "provider": "none",
            "raw_outcome": {"wdl": None},
            "normalized_outcome": {"outcome_class": "unavailable"},
            "clock": {"actual_clock_interpretation": "unresolved"},
            "moves": [],
            "completeness": "none",
            "limitations": ["mock"],
            "failure": "provider_unavailable",
            "game_status": {"is_game_over": False},
            "meta": {"stockfish_searches": 0, "llm_calls": 0},
        }


def _tools(path: str, max_skills: int = 0) -> ChessTools:
    return ChessTools(
        _DummyClient(),  # type: ignore[arg-type]
        position={"start_fen": "4k3/8/8/8/8/4K3/8/R7 w - - 0 1", "moves": []},
        fen="4k3/8/8/8/8/4K3/8/R7 w - - 0 1",
        limits={"depth": 12},
        engine_real=False,
        endgame_path=path,
        endgame_max_skill_calls=max_skills,
        endgame_max_tb_probes=2,
        endgame_enabled=True,
    )


def test_conceptual_blocks_skills_without_escalation():
    tools = _tools("conceptual_technique", 0)
    out = asyncio.run(tools.run("review_move", {"move": "a1a8"}))
    assert "error" in out
    assert "escalation" in out["error"].lower() or "forbids" in out["error"].lower()


def test_escalation_grant_then_refuse_loop():
    tools = _tools("conceptual_technique", 0)
    first = asyncio.run(tools.run("request_endgame_escalation", {"reason": "unresolved check tactic on the rook", "need_engine_skills": True}))
    assert first["granted"] is True
    assert tools.investigation.endgame_escalation_granted is True
    second = asyncio.run(tools.run("request_endgame_escalation", {"reason": "another reason", "need_engine_skills": True}))
    assert second["granted"] is False


def test_provisional_escalation_refused():
    s = InvestigationState(question="q", fen="x")
    s.endgame_path = "conceptual_technique"
    assert s.grant_endgame_escalation("needs_live_investigation") is False
    assert s.endgame_escalation_granted is False


def test_tablebase_budget_and_reuse():
    tools = _tools("tablebase_supported", 0)
    a = asyncio.run(tools.run("tablebase_probe", {"include_moves": False, "moves": None, "compare_only": False}))
    assert a.get("probe_status") == "provider_unavailable"
    assert tools.investigation.endgame_tb_probes == 1
    b = asyncio.run(tools.run("tablebase_probe", {"include_moves": False, "moves": None, "compare_only": False}))
    assert b.get("reused") is True
    assert tools.investigation.endgame_tb_probes == 1  # no second spend


def test_endgame_skill_allowed_matrix():
    s = InvestigationState(question="q", fen="x")
    s.endgame_path = "factual_direct"
    s.endgame_max_skill_calls = 2
    assert s.endgame_skill_allowed() is False
    s.grant_endgame_escalation("missing concrete defense against rook capture")
    assert s.endgame_skill_allowed() is True

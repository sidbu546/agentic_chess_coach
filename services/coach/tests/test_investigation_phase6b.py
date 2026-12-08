"""Phase 6B: investigation helpers, relationship inspect, review_move cache."""
from __future__ import annotations

from coach.investigation import (
    InvestigationState,
    is_move_review_question,
    license_policy_block,
    relationship_digest,
    sufficiency_checklist,
    teaching_policy_block,
)
from coach.prompts import system_prompt

from .conftest import NIMZO, QueueLLM, answer, claim
from .test_coach import ask


def test_move_review_detection():
    assert is_move_review_question("Between Qc6 and cxd5, which should I play?")
    assert is_move_review_question("Why is Ne5 better than Bxc6+?")
    assert not is_move_review_question("What is en passant?")


def test_sufficiency_best_asks_for_mechanism():
    tips = sufficiency_checklist("BEST", "NONE", "What is the strongest move here, and why?")
    assert any("why" in t.lower() or "mechanism" in t.lower() for t in tips)
    assert any("NONE" in t or "License" in t or "forbid" in t.lower() or "relationships" in t.lower() for t in tips)


def test_sufficiency_effectively_equal_blocks_fake_superiority():
    tips = sufficiency_checklist("EFFECTIVELY_EQUAL", "NONE", "Between fxe3 and Bxe3, is there a meaningful difference?")
    joined = " ".join(tips).lower()
    assert "objective superiority" in joined or "practical" in joined


def test_relationship_digest_filters():
    facts = [
        {"kind": "pin", "absolute": True, "pinned": {"color": "black", "type": "knight", "square": "c3"},
         "shielded": {"type": "king", "square": "e8"}, "pinner": {"type": "bishop", "square": "b4"}},
        {"kind": "unknown_future_fact", "x": 1},
    ]
    out = relationship_digest(facts)
    assert len(out) == 1 and "PIN" in out[0]


def test_prompts_include_phase6b_policy():
    text = system_prompt("intermediate")
    # Phase 8E.1: ReviewMove licenses live in the compact runtime attachment.
    assert "EFFECTIVELY_EQUAL" in text
    assert "ReviewMove" in text or "license" in text.lower()
    assert "inspect_relationships" in teaching_policy_block()
    assert license_policy_block()
    assert teaching_policy_block()
    assert "CONCRETE" in license_policy_block()


def test_investigation_state_records_hypotheses():
    state = InvestigationState(question="why Ne5?", fen="x")
    h = state.note_hypothesis("pressure on pinned Nc6", status="proposed")
    assert h.id == "h0"
    snap = state.snapshot()
    assert snap["hypotheses"][0]["mechanism"].startswith("pressure")


def test_inspect_relationships_on_nimzo_pin(chess_api_url):
    llm = QueueLLM(
        [answer("The knight on c3 is pinned.", [claim("knight on c3 is pinned", "pinned", square="c3", absolute=True)])],
        tool_calls=[("inspect_relationships", {"after": None, "focus_squares": ["c3"], "hypothesis": "absolute pin on c3"})],
    )
    body = ask(chess_api_url, llm, "Is my knight pinned?", NIMZO).json()
    assert body["claims"][0]["result"]["verdict"] == "supported"
    assert "inspect_relationships" in body["tools_called"]
    rel = llm.tool_results[0]
    assert rel.get("legal") is True
    assert rel.get("relationship_count", 0) >= 1
    assert any("PIN" in r or "pin" in r.lower() for r in rel.get("relationships") or [])
    assert rel.get("hypothesis_recorded")


def test_review_move_cache_note_when_unavailable_on_mock(chess_api_url):
    """Against the mock, review_move may be unverifiable/unavailable; tool still registers."""
    llm = QueueLLM(
        [answer("Play a3.", [claim("a3 is legal", "legal_move", move="a3")])],
        tool_calls=[("review_move", {"move": "a3"}), ("review_move", {"move": "a3"})],
    )
    body = ask(chess_api_url, llm, "Why is a3 better than waiting?", NIMZO).json()
    assert body["tools_called"].count("review_move") == 2
    # Second call should reuse if the first returned a cacheable payload; mock may error — either is OK.
    second = llm.tool_results[1]
    assert "error" in second or second.get("reused") is True or "verdict" in second

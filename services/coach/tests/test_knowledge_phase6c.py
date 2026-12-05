"""Phase 6C: knowledge retrieval, provenance, negative controls, hypothesis semantics."""
from __future__ import annotations

from coach.investigation import InvestigationState
from coach.knowledge import load_library, retrieve_knowledge
from coach.knowledge.retrieve import format_retrieval_block, score_record
from coach.knowledge.schema import KnowledgeRecord

from .conftest import NIMZO, QueueLLM, answer, claim
from .test_coach import ask


def test_library_loads_and_has_bounded_size():
    lib = load_library()
    assert 10 <= len(lib) <= 20
    ids = {r.id for r in lib}
    assert "K002_pressure_on_pin" in ids
    assert "K014_restricted_mobility_not_trapped" in ids
    for r in lib:
        assert r.provenance.get("not_from_final_test") is True


def test_pin_question_retrieves_pin_principle():
    facts = [{"kind": "pin", "absolute": True, "pinned": {"color": "white", "type": "knight", "square": "c3"},
              "shielded": {"type": "king", "square": "e1"}, "pinner": {"type": "bishop", "square": "b4"}}]
    hits = retrieve_knowledge(facts=facts, question="What is the strongest move here, and why?", limit=4)
    ids = [h.record.id for h in hits]
    assert "K002_pressure_on_pin" in ids
    assert all(h.score > 0 for h in hits)


def test_equal_compare_retrieves_practical_tradeoff():
    hits = retrieve_knowledge(
        facts=[],
        question="Between Bxe3 and fxe3, which should I play, and is there a meaningful difference?",
        limit=4,
    )
    ids = [h.record.id for h in hits]
    assert "K005_equal_capture_tradeoffs" in ids


def test_missing_required_facts_rejects_unless_tagged():
    rec = KnowledgeRecord(
        id="T_req",
        concept="needs hanging",
        category="tactics_material",
        description="x",
        required_facts=["hanging"],
        question_tags=["zzz_unique_tag"],
    )
    s, reasons = score_record(rec, fact_kinds=set(), question="best move?", question_tokens={"best", "move"})
    assert s == 0.0
    assert "missing" in reasons[0]


def test_negative_control_suppressed_without_strong_match():
    hits = retrieve_knowledge(facts=[{"kind": "pin"}], question="hello", limit=6)
    ids = [h.record.id for h in hits]
    assert "K013_irrelevant_relationship" not in ids
    assert "K014_restricted_mobility_not_trapped" not in ids


def test_trapped_question_surfaces_mobility_caution():
    hits = retrieve_knowledge(facts=[], question="Is the knight trapped?", limit=4)
    ids = [h.record.id for h in hits]
    assert "K014_restricted_mobility_not_trapped" in ids


def test_knowledge_disabled_returns_empty():
    assert retrieve_knowledge(facts=[{"kind": "pin"}], question="why pin?", enabled=False) == []


def test_bounded_retrieval_limit():
    hits = retrieve_knowledge(facts=[{"kind": "pin"}, {"kind": "hanging"}, {"kind": "check"}], question="best why pin hanging check", limit=2)
    assert len(hits) <= 2


def test_hypothesis_status_not_supported_from_relationships_alone():
    state = InvestigationState(question="why?", fen="x")
    h = state.note_hypothesis("pressure pin", status="supporting_observations", evidence_refs=["PIN"])
    assert h.status == "supporting_observations"
    assert h.status != "supported_in_scope"


def test_consult_knowledge_tool(chess_api_url):
    llm = QueueLLM(
        [answer("The knight is pinned.", [claim("knight on c3 is pinned", "pinned", square="c3", absolute=True)])],
        tool_calls=[("consult_knowledge", {"focus": "pin"})],
    )
    body = ask(chess_api_url, llm, "Why is a3 useful against the pin?", NIMZO).json()
    assert "consult_knowledge" in body["tools_called"]
    result = llm.tool_results[0]
    assert result.get("enabled") is True
    assert any(p["id"].startswith("K") for p in result.get("principles") or [])


def test_context_includes_knowledge_for_pin_question(chess_api_url):
    llm = QueueLLM([answer("Play a3.", [claim("a3 is legal", "legal_move", move="a3")])])
    ask(chess_api_url, llm, "What is the strongest move here, and why?", NIMZO)
    user = llm.calls[0]["messages"][-1]["content"]
    assert "K002_pressure_on_pin" in user or "pin" in user.lower()
    assert "Advisory only" in user or "advisory" in user.lower() or "not proof" in user.lower() or "Potentially relevant" in user


def test_format_retrieval_block_empty():
    assert format_retrieval_block([]) == ""

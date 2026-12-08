"""Phase 7C opening-context service (no Stockfish/LLM)."""
from __future__ import annotations

from chess_service.handlers.opening_context import opening_context
from chess_service.openings.prompt_context import prompt_facing_context
from chess_service.openings.service import resolve_opening_name


def test_resolve_french_name():
    r = resolve_opening_name("French Defense")
    assert r["resolved"]
    assert "French" in r["resolved"]["name"]


def test_requested_opening_overrides_board():
    # Italian on board, French requested
    body = opening_context(
        {
            "position": {"moves": ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"]},
            "opening_query": "French Defense",
            "question": "What is the idea of the French Defence?",
            "projection": "general_opening_explanation",
            "execution_path": "conceptual_synthesis",
        }
    )
    assert body["meta"]["stockfish_searches"] == 0
    assert body["meta"]["llm_calls"] == 0
    req = body["package"]["requested_opening"]
    assert "French" in (req.get("resolved_name") or "")
    board = body["package"]["board_opening"]
    assert any("Italian" in (e.get("name") or "") for e in (board.get("exact") or []))
    assert any("differs" in u.lower() for u in body["package"].get("uncertainty") or [])
    assert body["prompt_context"]["serialized_bytes"] < body["package"]["serialized_bytes"]


def test_direct_identity_answer():
    body = opening_context(
        {
            "sans": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"],
            "projection": "opening_identification",
            "execution_path": "direct_lookup",
            "include_trajectories": False,
        }
    )
    assert body["direct_answer"]
    assert "ECO" in body["direct_answer"] or "eco" in body["direct_answer"].lower() or "matches" in body["direct_answer"].lower()


def test_prompt_facing_smaller_than_package():
    body = opening_context(
        {
            "sans": ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"],
            "question": "najdorf vs classical",
            "projection": "variation_comparison",
            "contrast_with": "Sicilian Defense: Classical",
            "execution_path": "conceptual_synthesis",
        }
    )
    pf = prompt_facing_context(body["package"], path="conceptual_synthesis")
    assert pf["serialized_bytes"] <= body["prompt_context"]["serialized_bytes"] + 500
    assert pf["serialized_bytes"] < 12000

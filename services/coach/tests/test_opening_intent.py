"""Phase 7C deterministic opening intent routing."""
from __future__ import annotations

from coach.opening_intent import route_opening_intent


def test_identify_path():
    r = route_opening_intent("What opening is this?")
    assert r.path == "direct_lookup"
    assert r.projection == "opening_identification"
    assert r.allow_engine_tools is False


def test_french_unrelated_to_board_signal():
    r = route_opening_intent("What is the idea of the French Defence?")
    assert r.path == "conceptual_synthesis"
    assert r.opening_query
    assert "french" in r.opening_query.lower() or "French" in (r.opening_query or "")


def test_najdorf_vs_classical():
    r = route_opening_intent("What is the difference between the Najdorf and the Classical Sicilian?")
    assert r.path == "conceptual_synthesis"
    assert r.projection == "variation_comparison"


def test_move_review_not_forced_opening():
    r = route_opening_intent("Why was Nf5 a mistake?")
    assert r.path == "none"


def test_sacrifice_investigation():
    r = route_opening_intent("Is the King's Gambit sacrifice sound here?", ply_count=6)
    assert r.path == "active_investigation"
    assert r.max_skill_calls >= 1
    assert r.allow_engine_tools is True


def test_unrelated_middlegame():
    r = route_opening_intent("Who is better after this queen trade?", ply_count=40)
    assert r.path == "none"

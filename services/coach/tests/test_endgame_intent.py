"""Phase 8C deterministic endgame intent routing and domain precedence."""
from __future__ import annotations

from coach.endgame_intent import resolve_domain_routes, route_endgame_intent


def test_opposition_conceptual():
    r = route_endgame_intent("What is opposition?")
    assert r.path == "conceptual_technique"
    assert r.projection == "general_technique"
    assert r.include_tablebase is False


def test_teach_lucena_on_startpos():
    r = route_endgame_intent(
        "Teach me Lucena",
        fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    )
    assert r.path == "conceptual_technique"
    assert r.projection == "general_technique"
    assert r.technique_query and "lucena" in r.technique_query


def test_is_this_lucena_position_specific():
    r = route_endgame_intent(
        "Is this a Lucena position?",
        fen="1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1",
    )
    assert r.path == "tablebase_supported"
    assert r.projection == "named_theoretical"
    assert r.include_tablebase is True


def test_terminal_factual():
    r = route_endgame_intent("Is this checkmate?", game_over=True, status_state="checkmate")
    assert r.path == "factual_direct"
    assert r.factual_complete is True


def test_tablebase_outcome_question():
    r = route_endgame_intent("What is the exact tablebase result here?")
    assert r.path == "factual_direct"
    assert r.include_tablebase is True


def test_move_review_low_material_engine():
    r = route_endgame_intent(
        "Why was Ka7 a mistake?",
        fen="4k3/8/8/8/8/4K3/8/R7 w - - 0 1",
    )
    assert r.path == "engine_assisted"
    assert r.allow_engine_tools is True


def test_low_material_alone_not_endgame_teaching():
    r = route_endgame_intent(
        "Who is better?",
        fen="4k3/8/8/8/8/4K3/8/R7 w - - 0 1",
    )
    assert r.path == "none"


def test_domain_precedence_technique_vs_opening():
    o, e, d = resolve_domain_routes("How does the Philidor technique work?")
    assert d == "endgame"
    assert e.path == "conceptual_technique"
    assert o.path == "none"


def test_domain_precedence_opening():
    o, e, d = resolve_domain_routes("What is the idea of the Italian Game?")
    assert d == "opening"
    assert o.path == "conceptual_synthesis"
    assert e.path == "none"


def test_move_review_not_forced_endgame():
    r = route_endgame_intent("Why was Nf5 a mistake?", fen="r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    assert r.path == "none"


def test_complex_conversion_routes_engine_assisted():
    r = route_endgame_intent(
        "How do I convert this rook endgame?",
        fen="8/5k2/8/8/8/4R3/5PK1/8 w - - 0 1",
    )
    assert r.path == "engine_assisted"
    assert "complex_endgame_investigation" in r.reasons
    assert r.allow_engine_tools is True


def test_fortress_question_routes_investigation():
    r = route_endgame_intent(
        "How do I hold this fortress-like endgame?",
        fen="8/8/5k2/5p2/5P2/5K2/8/4B3 w - - 0 1",
    )
    assert r.path == "engine_assisted"
    assert r.projection == "defensive_technique"
    assert "complex_endgame_investigation" in r.reasons


def test_should_i_exchange_routes_transition():
    r = route_endgame_intent(
        "Should I exchange queens into this endgame?",
        fen="4k3/8/8/8/8/8/4Q3/4K2q w - - 0 1",
    )
    assert r.path == "engine_assisted"
    assert r.projection == "endgame_transition"


def test_ordinary_endgame_fact_not_auto_investigation():
    """Do not invoke complex investigation for every endgame mention."""
    r = route_endgame_intent("What is a passed pawn in the endgame?")
    assert r.path == "conceptual_technique"
    assert "complex_endgame_investigation" not in r.reasons

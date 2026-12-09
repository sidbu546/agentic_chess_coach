"""Phase 9 / 9.0: deterministic workspace navigation and variation references."""
from __future__ import annotations

from coach.schemas import WorkspaceContext
from coach.working_context import PlayableVariation, variation_id_for
from coach.workspace import move_to_ply, resolve_navigation_intent, resolve_variation_reference


def _var(sans: list[str], *, title: str = "", start: str = "start", uci_prefix: str = "a") -> PlayableVariation:
    steps = [
        {
            "uci": f"{uci_prefix}{i}{s.lower()}",
            "san": s,
            "fen": f"f{uci_prefix}{i}",
            "state": "ongoing",
            "in_check": False,
            "winner": None,
        }
        for i, s in enumerate(sans)
    ]
    ucis = [s["uci"] for s in steps]
    vid = variation_id_for(start, ucis)
    label = title or " ".join(sans)
    return PlayableVariation(variation_id=vid, title=title or label, label=label, start_fen=start, steps=steps)


def test_move_to_ply_white_black():
    assert move_to_ply(1, "white", "after") == 1
    assert move_to_ply(1, "black", "after") == 2
    assert move_to_ply(2, "white", "after") == 3
    assert move_to_ply(2, "black", "after") == 4
    assert move_to_ply(2, "black", "before") == 3


def test_go_start_and_relative_absolute_target():
    ws = WorkspaceContext(game_version=7, current_node_id="n4", current_ply=4, path_length=4)
    a, clarify = resolve_navigation_intent("Go back to the starting position", workspace=ws)
    assert clarify is None
    assert a[0].type == "go_start" and a[0].expected_game_version == 7
    assert a[0].from_node_id == "n4" and a[0].target_ply == 0

    b, _ = resolve_navigation_intent("go back one move", workspace=ws)
    assert b[0].type == "go_relative" and b[0].delta == -1
    assert b[0].target_ply == 3
    assert b[0].from_node_id == "n4"

    c, _ = resolve_navigation_intent("move forward 2 moves", workspace=ws)
    assert c[0].type == "go_relative" and c[0].delta == 2 and c[0].target_ply == 6


def test_go_to_second_move_and_blacks_second():
    a, _ = resolve_navigation_intent("go back to the second move")
    assert a[0].type == "go_move"
    assert a[0].move_number == 2 and a[0].color == "white" and a[0].ply == 3
    assert a[0].target_ply == 3

    b, _ = resolve_navigation_intent("Return to after Black's second move")
    assert b[0].type == "go_move"
    assert b[0].color == "black" and b[0].move_number == 2 and b[0].ply == 4


def test_discussion_does_not_navigate():
    a, c = resolve_navigation_intent("What was wrong with the second move?")
    assert a == [] and c is None
    assert resolve_navigation_intent("Why is e4 better here?")[0] == []
    assert resolve_navigation_intent("Explain the idea after Black's second move")[0] == []


def test_show_variation_requires_resolvable_target():
    a, clarify = resolve_navigation_intent("show that variation on the board")
    assert a == []
    assert clarify and "don't have a verified" in clarify.lower()

    v = _var(["e4", "e5"], title="King's pawn")
    b, c2 = resolve_navigation_intent("show that variation on the board", known_variations=[v])
    assert c2 is None
    assert b[0].type == "show_line"
    assert b[0].variation_id == v.variation_id
    assert b[0].line and b[0].line["steps"]


def test_show_second_variation_and_previous():
    v1 = _var(["e4", "c5"], title="Sicilian", uci_prefix="s")
    v2 = _var(["e4", "e5"], title="Open game", uci_prefix="o")
    v3 = _var(["e4", "e6"], title="French", uci_prefix="f")
    assert len({v1.variation_id, v2.variation_id, v3.variation_id}) == 3
    a, clarify = resolve_navigation_intent("Show the second variation", known_variations=[v1, v2, v3])
    assert clarify is None
    assert a[0].variation_id == v2.variation_id

    b, _ = resolve_navigation_intent(
        "Return to the previous variation",
        known_variations=[v1, v2, v3],
        last_shown_variation_id=v3.variation_id,
    )
    assert b[0].variation_id == v2.variation_id


def test_show_earlier_suggested_line():
    v1 = _var(["Bg5", "e6"], title="Bg5 line", uci_prefix="b")
    a, _ = resolve_navigation_intent("Show me the line you suggested earlier", known_variations=[v1])
    assert a[0].variation_id == v1.variation_id


def test_ambiguous_variations_clarify():
    v1 = _var(["e4"], title="A", uci_prefix="a")
    v2 = _var(["d4"], title="B", uci_prefix="d")
    # Multiple known lines; "the variation" without that/this/earlier → clarify.
    a, clarify = resolve_variation_reference("show the variation on the board", known=[v1, v2])
    assert a is None
    assert clarify and "Which variation" in clarify


def test_answer_lines_preferred_for_that():
    older = _var(["a3"], title="old", uci_prefix="x")
    newer = _var(["Bg5"], title="new", uci_prefix="y")
    a, _ = resolve_navigation_intent(
        "show that variation on the board",
        answer_variations=[newer],
        known_variations=[older, newer],
    )
    assert a[0].variation_id == newer.variation_id

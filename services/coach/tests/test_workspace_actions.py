"""Phase 9: deterministic workspace navigation intent."""
from __future__ import annotations

from coach.schemas import WorkspaceContext
from coach.workspace import move_to_ply, resolve_navigation_intent


def test_move_to_ply_white_black():
    assert move_to_ply(1, "white", "after") == 1
    assert move_to_ply(1, "black", "after") == 2
    assert move_to_ply(2, "white", "after") == 3
    assert move_to_ply(2, "black", "after") == 4
    assert move_to_ply(2, "black", "before") == 3


def test_go_start_and_relative():
    ws = WorkspaceContext(game_version=7, current_ply=4, path_length=4)
    a = resolve_navigation_intent("Go back to the starting position", workspace=ws)
    assert a[0].type == "go_start" and a[0].expected_game_version == 7

    b = resolve_navigation_intent("go back one move", workspace=ws)
    assert b[0].type == "go_relative" and b[0].delta == -1

    c = resolve_navigation_intent("move forward 2 moves", workspace=ws)
    assert c[0].type == "go_relative" and c[0].delta == 2


def test_go_to_second_move_and_blacks_second():
    a = resolve_navigation_intent("go back to the second move")
    assert a[0].type == "go_move"
    assert a[0].move_number == 2 and a[0].color == "white" and a[0].ply == 3

    b = resolve_navigation_intent("Return to after Black's second move")
    assert b[0].type == "go_move"
    assert b[0].color == "black" and b[0].move_number == 2 and b[0].ply == 4


def test_discussion_does_not_navigate():
    assert resolve_navigation_intent("What was wrong with the second move?") == []
    assert resolve_navigation_intent("Why is e4 better here?") == []
    assert resolve_navigation_intent("Explain the idea after Black's second move") == []


def test_show_variation_emits_action():
    a = resolve_navigation_intent("show that variation on the board", has_lines=False)
    assert a[0].type == "show_line" and a[0].line_index == 0
    b = resolve_navigation_intent("show that variation on the board", has_lines=True)
    assert b[0].type == "show_line"

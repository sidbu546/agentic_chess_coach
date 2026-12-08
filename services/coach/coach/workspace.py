"""Phase 9: typed workspace actions + deterministic navigation intent.

Investigation (Phase 8E) may examine other positions without moving the board.
These actions are emitted only when the player explicitly asks to navigate or
display a variation on the board. The frontend validates and executes them.
"""
from __future__ import annotations

import re
from typing import Literal

from .schemas import WorkspaceAction, WorkspaceContext


# Explicit navigation / display — not mere discussion of a past move.
_NAV_START = re.compile(
    r"\b(?:go|return|navigate|jump|take\s+me|show\s+me)?\s*(?:to\s+|back\s+to\s+)?"
    r"(?:the\s+)?(?:starting|initial|start)\s+position\b|"
    r"\b(?:back\s+to|go\s+to)\s+(?:the\s+)?(?:beginning|start)\b",
    re.I,
)
_NAV_END = re.compile(
    r"\b(?:go|jump|navigate)\s+to\s+(?:the\s+)?(?:end|latest|current\s+end)\b|"
    r"\b(?:return|go)\s+to\s+(?:the\s+)?(?:latest|final)\s+position\b|"
    r"\breturn\s+to\s+(?:my\s+)?(?:original\s+)?game\b|"
    r"\b(?:close|exit)\s+(?:the\s+)?(?:variation|line|preview)\b",
    re.I,
)
_NAV_REL = re.compile(
    r"\b(?:go\s+)?back(?:ward)?s?\s+(?:one|1|a)\s+moves?\b|"
    r"\b(?:go\s+)?back\s+one\b|"
    r"\bundo\s+(?:one\s+)?moves?\b|"
    r"\b(?:go\s+)?forward(?:s)?\s+(?:one|1|a)\s+moves?\b|"
    r"\b(?:go\s+)?back(?:ward)?s?\s+(\d+)\s+moves?\b|"
    r"\b(?:go\s+)?forward(?:s)?\s+(\d+)\s+moves?\b|"
    r"\bmove\s+forward\s+(\d+)\s+moves?\b",
    re.I,
)
_NAV_MOVE = re.compile(
    r"\b(?:go\s+back\s+to|return\s+to|go\s+to|navigate\s+to|jump\s+to|show(?:\s+me)?)\s+"
    r"(?:(?:the\s+)?(?:position\s+)?(?:after|before)\s+)?"
    r"(?:(white|black)(?:'s)?\s+)?"
    r"(?:(?:the\s+)?(?:first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th)\s+move|"
    r"(?:move\s+)?(\d+)(?:st|nd|rd|th)?(?:\s+move)?)\b",
    re.I,
)
_SHOW_LINE = re.compile(
    r"\b(?:show|display|play|open)\s+(?:me\s+)?(?:that|this|the|your)?\s*"
    r"(?:variation|line|continuation|recommendation)(?:\s+on\s+the\s+board)?\b|"
    r"\b(?:show|play)\s+(?:it|that)\s+on\s+the\s+board\b|"
    r"\bplay\s+your\s+recommended\s+move\b",
    re.I,
)
# Discussion without display — do not navigate.
_DISCUSS_ONLY = re.compile(
    r"\b(?:what(?:'s| is)|why|how|explain|evaluate|compare|idea|ideas|threat|"
    r"plan|plans|better|worse|instead)\b",
    re.I,
)
_ORDINAL = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
}


def _ordinal_from_text(text: str) -> int | None:
    for word, n in _ORDINAL.items():
        if re.search(rf"\b{word}\b", text, re.I):
            return n
    return None


def move_to_ply(move_number: int, color: Literal["white", "black"], when: Literal["after", "before"] = "after") -> int:
    """Convert move-number language to ply count from the start (White to move at ply 0)."""
    if move_number < 1:
        return 0
    if color == "white":
        after = 2 * move_number - 1
    else:
        after = 2 * move_number
    if when == "before":
        return max(0, after - 1)
    return after


def resolve_navigation_intent(
    question: str,
    *,
    workspace: WorkspaceContext | None = None,
    has_lines: bool = False,
) -> list[WorkspaceAction]:
    """Return typed workspace actions for unambiguous navigation/display requests.

    Returns [] when the question is investigative/discussion-only or ambiguous.
    """
    q = (question or "").strip()
    if not q:
        return []
    ws = workspace or WorkspaceContext()
    stamp = ws.game_version

    # Prefer explicit display-of-variation when both patterns match.
    if _SHOW_LINE.search(q):
        return [
            WorkspaceAction(
                type="show_line",
                line_index=0,
                expected_game_version=stamp,
                label="show the first verified variation on the board"
                if has_lines
                else "show a verified variation (use Play on a coach line if none is attached)",
            )
        ]

    if _NAV_START.search(q):
        return [
            WorkspaceAction(
                type="go_start",
                expected_game_version=stamp,
                label="starting position",
            )
        ]

    if re.search(r"\breturn\s+to\s+(?:my\s+)?(?:original\s+)?game\b", q, re.I) or re.search(
        r"\b(?:close|exit)\s+(?:the\s+)?(?:variation|line|preview)\b", q, re.I
    ):
        return [
            WorkspaceAction(
                type="close_line",
                expected_game_version=stamp,
                label="return to the game board",
            )
        ]

    if _NAV_END.search(q) and not re.search(r"\breturn\s+to\s+(?:my\s+)?(?:original\s+)?game\b", q, re.I):
        return [
            WorkspaceAction(
                type="go_end",
                expected_game_version=stamp,
                label="end of the current line",
            )
        ]

    mrel = _NAV_REL.search(q)
    if mrel:
        text = mrel.group(0).lower()
        n = 1
        for g in mrel.groups():
            if g and g.isdigit():
                n = int(g)
                break
        if "forward" in text:
            return [
                WorkspaceAction(
                    type="go_relative",
                    delta=n,
                    expected_game_version=stamp,
                    label=f"forward {n} move{'s' if n != 1 else ''}",
                )
            ]
        return [
            WorkspaceAction(
                type="go_relative",
                delta=-n,
                expected_game_version=stamp,
                label=f"back {n} move{'s' if n != 1 else ''}",
            )
        ]

    mm = _NAV_MOVE.search(q)
    if mm:
        color_raw = (mm.group(1) or "").lower() or None
        num_raw = mm.group(2)
        move_number = int(num_raw) if num_raw else _ordinal_from_text(mm.group(0))
        if move_number is None:
            return []
        color: Literal["white", "black"] = "black" if color_raw == "black" else "white"
        when: Literal["after", "before"] = "before" if re.search(r"\bbefore\b", mm.group(0), re.I) else "after"
        # Bare "move N" / "second move" without a color → after White's Nth move.
        if not color_raw and not re.search(r"\b(white|black)\b", mm.group(0), re.I):
            color = "white"
        ply = move_to_ply(move_number, color, when)
        side = "Black" if color == "black" else "White"
        return [
            WorkspaceAction(
                type="go_move",
                move_number=move_number,
                color=color,
                when=when,
                ply=ply,
                expected_game_version=stamp,
                label=f"{when} {side}'s move {move_number}",
            )
        ]

    # "go back to the first move" without matching above — ordinal-only phrase
    if re.search(r"\b(?:go\s+back\s+to|return\s+to|go\s+to)\s+(?:the\s+)?(first|second|third)\s+move\b", q, re.I):
        n = _ordinal_from_text(q) or 1
        ply = move_to_ply(n, "white", "after")
        return [
            WorkspaceAction(
                type="go_move",
                move_number=n,
                color="white",
                when="after",
                ply=ply,
                expected_game_version=stamp,
                label=f"after White's move {n}",
            )
        ]

    return []


def workspace_policy_note() -> str:
    return (
        "Workspace navigation (Phase 9): Investigating another position does not move the "
        "player's displayed board. Only when the player explicitly asks to go to / show / "
        "return to a position or variation should the board change — the system attaches "
        "typed workspace actions for those requests. Do not claim the board moved unless "
        "an action is attached. Distinguish discussing a past move from displaying it."
    )

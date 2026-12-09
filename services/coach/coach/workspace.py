"""Phase 9: typed workspace actions + deterministic navigation intent.

Investigation (Phase 8E) may examine other positions without moving the board.
These actions are emitted only when the player explicitly asks to navigate or
display a variation on the board. The frontend validates and executes them.

Phase 9.0: absolute targets for relative nav; stable variation references from
working context (not only line_index on the current answer).
"""
from __future__ import annotations

import re
from typing import Any, Literal

from .schemas import WorkspaceAction, WorkspaceContext
from .working_context import PlayableVariation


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
    r"\bplay\s+your\s+recommended\s+move\b|"
    r"\b(?:show|display|play)\s+(?:me\s+)?(?:the\s+)?(?:line|variation)\s+you\s+suggested\s+earlier\b|"
    r"\breturn\s+to\s+(?:the\s+)?(?:previous|last)\s+variation\b",
    re.I,
)
_SHOW_ORDINAL = re.compile(
    r"\b(?:show|display|play|open)\s+(?:me\s+)?(?:the\s+)?"
    r"(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|\d+)(?:st|nd|rd|th)?"
    r"\s+(?:variation|line)\b",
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


def _stamp(ws: WorkspaceContext) -> dict[str, Any]:
    return {
        "expected_game_version": ws.game_version,
        "from_node_id": ws.current_node_id,
    }


def _show_action(var: PlayableVariation, ws: WorkspaceContext) -> WorkspaceAction:
    return WorkspaceAction(
        type="show_line",
        variation_id=var.variation_id,
        line={
            "title": var.title,
            "start_fen": var.start_fen,
            "steps": var.steps,
            "variation_id": var.variation_id,
            "label": var.label,
            "provenance": var.provenance,
        },
        label=var.label,
        **_stamp(ws),
    )


def _list_available(variations: list[PlayableVariation]) -> str:
    if not variations:
        return "I don't have a verified playable variation from earlier in this conversation to show."
    bits = [f"{i}. {v.label}" for i, v in enumerate(variations[-5:], start=1)]
    return "Which variation should I show?\n" + "\n".join(bits)


def resolve_variation_reference(
    question: str,
    *,
    answer_lines: list[PlayableVariation] | None = None,
    known: list[PlayableVariation] | None = None,
    last_shown_id: str | None = None,
) -> tuple[PlayableVariation | None, str | None]:
    """Resolve an explicit show-variation request to one playable ref, or a clarify message.

    Returns (variation, None) on success, (None, clarify) when the player asked to show
    something but no single target can be chosen, (None, None) when this is not a show request.
    """
    q = (question or "").strip()
    if not q:
        return None, None

    answer_lines = list(answer_lines or [])
    known = list(known or [])
    # Prefer answer-local lines for ordinal "first/second in this answer", else session known.
    pool_answer = [v for v in answer_lines if v.steps]
    pool_known = [v for v in known if v.steps]
    # Dedupe known by id, preserving order (oldest → newest).
    by_id: dict[str, PlayableVariation] = {}
    for v in pool_known:
        by_id[v.variation_id] = v
    for v in pool_answer:
        by_id[v.variation_id] = v
    pool_all = list(by_id.values())

    m_ord = _SHOW_ORDINAL.search(q)
    if m_ord:
        raw = m_ord.group(1).lower()
        n = int(raw) if raw.isdigit() else (_ORDINAL.get(raw) or 0)
        # Ordinal without "earlier" → prefer current answer lines, else known.
        source = pool_answer if pool_answer else pool_all
        if n < 1 or n > len(source):
            return None, _list_available(source or pool_all)
        return source[n - 1], None

    if not _SHOW_LINE.search(q):
        return None, None

    # "previous / return to previous variation"
    if re.search(r"\b(?:previous|last)\s+variation\b", q, re.I) or re.search(
        r"\breturn\s+to\s+(?:the\s+)?(?:previous|last)\s+variation\b", q, re.I
    ):
        if last_shown_id:
            for v in reversed(pool_all):
                if v.variation_id == last_shown_id:
                    # previous = the one before last shown, else last shown itself
                    ids = [x.variation_id for x in pool_all]
                    try:
                        idx = ids.index(last_shown_id)
                        if idx > 0:
                            return pool_all[idx - 1], None
                    except ValueError:
                        pass
                    return v, None
        if len(pool_all) >= 2:
            return pool_all[-2], None
        if len(pool_all) == 1:
            return pool_all[-1], None
        return None, _list_available([])

    # "that / this / suggested earlier" → newest known, preferring answer lines
    source = pool_answer if pool_answer else pool_all
    if len(source) == 1:
        return source[0], None
    if len(source) > 1:
        # Unambiguous "that" / "earlier" → most recent
        if re.search(r"\b(?:that|this|earlier|suggested)\b", q, re.I):
            return source[-1], None
        return None, _list_available(source)
    return None, _list_available([])


def resolve_navigation_intent(
    question: str,
    *,
    workspace: WorkspaceContext | None = None,
    answer_variations: list[PlayableVariation] | None = None,
    known_variations: list[PlayableVariation] | None = None,
    last_shown_variation_id: str | None = None,
) -> tuple[list[WorkspaceAction], str | None]:
    """Return (actions, clarify_note).

    clarify_note is set when the player asked to show a variation but none could be
    resolved — callers should append it to the answer and emit no executable show_line.
    """
    q = (question or "").strip()
    if not q:
        return [], None
    ws = workspace or WorkspaceContext()
    stamp = _stamp(ws)

    var, clarify = resolve_variation_reference(
        q,
        answer_lines=answer_variations,
        known=known_variations,
        last_shown_id=last_shown_variation_id,
    )
    if clarify is not None:
        return [], clarify
    if var is not None:
        return [_show_action(var, ws)], None

    if _NAV_START.search(q):
        return [
            WorkspaceAction(
                type="go_start",
                target_ply=0,
                label="starting position",
                **stamp,
            )
        ], None

    if re.search(r"\breturn\s+to\s+(?:my\s+)?(?:original\s+)?game\b", q, re.I) or re.search(
        r"\b(?:close|exit)\s+(?:the\s+)?(?:variation|line|preview)\b", q, re.I
    ):
        return [
            WorkspaceAction(
                type="close_line",
                label="return to the game board",
                **stamp,
            )
        ], None

    if _NAV_END.search(q) and not re.search(r"\breturn\s+to\s+(?:my\s+)?(?:original\s+)?game\b", q, re.I):
        return [
            WorkspaceAction(
                type="go_end",
                label="end of the current line",
                **stamp,
            )
        ], None

    mrel = _NAV_REL.search(q)
    if mrel:
        text = mrel.group(0).lower()
        n = 1
        for g in mrel.groups():
            if g and g.isdigit():
                n = int(g)
                break
        delta = n if "forward" in text else -n
        # Absolute target from request-time ply (selected-node cursor is not game revision).
        target_ply = max(0, int(ws.current_ply or 0) + delta)
        return [
            WorkspaceAction(
                type="go_relative",
                delta=delta,
                target_ply=target_ply,
                label=f"{'forward' if delta > 0 else 'back'} {abs(delta)} move{'s' if abs(delta) != 1 else ''}",
                **stamp,
            )
        ], None

    mm = _NAV_MOVE.search(q)
    if mm:
        color_raw = (mm.group(1) or "").lower() or None
        num_raw = mm.group(2)
        move_number = int(num_raw) if num_raw else _ordinal_from_text(mm.group(0))
        if move_number is None:
            return [], None
        color: Literal["white", "black"] = "black" if color_raw == "black" else "white"
        when: Literal["after", "before"] = "before" if re.search(r"\bbefore\b", mm.group(0), re.I) else "after"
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
                target_ply=ply,
                label=f"{when} {side}'s move {move_number}",
                **stamp,
            )
        ], None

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
                target_ply=ply,
                label=f"after White's move {n}",
                **stamp,
            )
        ], None

    return [], None


def workspace_policy_note() -> str:
    return (
        "Workspace navigation (Phase 9): Investigating another position does not move the "
        "player's displayed board. Only when the player explicitly asks to go to / show / "
        "return to a position or variation should the board change — the system attaches "
        "typed workspace actions for those requests. Do not claim the board moved unless "
        "an action is attached. Distinguish discussing a past move from displaying it. "
        "Previously discussed verified variations may be shown again by reference."
    )

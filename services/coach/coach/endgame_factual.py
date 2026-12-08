"""Path A: deterministic factual endgame answers (Phase 8C) — zero LLM when complete."""
from __future__ import annotations

from typing import Any


_WDL_LABEL = {
    2: "win (ordinary)",
    1: "cursed win (win under tablebase conventions, but the 50-move rule may intervene)",
    0: "draw",
    -1: "blessed loss (loss under tablebase conventions that may be saved by the 50-move rule)",
    -2: "loss (ordinary)",
}


def format_tablebase_factual(probe: dict[str, Any]) -> str | None:
    """Build a complete factual answer from a tablebase probe when it resolves the question."""
    status = probe.get("game_status") or {}
    if status.get("is_game_over"):
        state = status.get("state") or "terminal"
        return (
            f"The game is already over ({state}). No further moves are recommended; "
            "tablebase probing is skipped for terminal positions."
        )

    probe_status = probe.get("probe_status")
    raw = probe.get("raw_outcome") or {}
    norm = probe.get("normalized_outcome") or {}
    clock = probe.get("clock") or {}
    wdl = raw.get("wdl")
    if probe_status != "ok" or wdl is None:
        failure = probe.get("failure") or probe_status or "unavailable"
        return None if failure in {"provider_unavailable", "tables_missing"} else (
            f"Exact tablebase classification is not available for this position "
            f"(status={probe_status}, failure={failure}). "
            "This is not an engine estimate — it means exact evidence is missing."
        )

    label = _WDL_LABEL.get(int(wdl), f"WDL={wdl}")
    license_ = norm.get("claim_license") or "unspecified"
    notes = "; ".join((norm.get("notes") or [])[:2])
    clock_note = clock.get("actual_clock_interpretation") or "unresolved"
    lines = [
        f"Under tablebase conventions for the side to move, the exact classification is: {label} "
        f"(WDL={wdl}).",
        f"Claim license: {license_}. Actual-clock interpretation: {clock_note}.",
        "Raw WDL is not automatically the actual-game outcome under the current halfmove clock and history.",
        "DTZ is distance to zeroing (not mate distance).",
    ]
    if notes:
        lines.append(notes)
    limitations = probe.get("limitations") or []
    if limitations:
        lines.append(limitations[0])
    return " ".join(lines)


def format_terminal_factual(pos: dict[str, Any]) -> str | None:
    status = pos.get("status") or {}
    if not status.get("is_game_over"):
        return None
    state = status.get("state") or "game over"
    winner = status.get("winner")
    if state == "checkmate" and winner:
        return f"Yes — this is checkmate. {winner.capitalize()} wins. No legal moves remain for the side to move."
    if state == "stalemate":
        return "Yes — this is stalemate. The side to move has no legal moves and is not in check, so the game is a draw."
    draws = status.get("claimable_draws") or []
    if draws:
        return f"The position is drawn ({state}). Claimable draw reasons include: {', '.join(draws)}."
    return f"The game is over ({state})."


def format_material_factual(pos: dict[str, Any]) -> str | None:
    material = pos.get("material") or {}
    if not material:
        return None
    summary = material.get("summary")
    balance = material.get("balance_cp")
    if summary:
        extra = f" Nominal balance_cp={balance}." if balance is not None else ""
        return f"Material: {summary}.{extra} This is a counting convention, not a theoretical endgame outcome."
    return None

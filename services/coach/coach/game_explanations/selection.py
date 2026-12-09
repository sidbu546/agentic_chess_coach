"""Instructional critical-moment selection for Game Explanations (Phase 9C).

Policy (documented):
- Start from Game Review critical moments + exceptional/severe classifications.
- Score by instructional diversity and analytical significance — not only largest ES loss.
- Prefer a mix of: severe errors, missed opportunities, exceptional successes,
  opening decisions, structural/endgame transitions, defensive resources.
- Group neighboring plies into episodes (gap ≤ 2).
- Bound to max_moments (default 4–8); never force missing themes.
- Perspective filters which side's mistakes are prioritized (observer = both).
- Labels alone never guarantee selection; low-signal Book/Best are deprioritized.
"""
from __future__ import annotations

from typing import Any

from .artifact import moment_stub
from .compact import compact_review_evidence


THEME_TAGS = {
    "brilliant": "exceptional_success",
    "great": "exceptional_success",
    "miss": "missed_opportunity",
    "blunder": "severe_error",
    "mistake": "significant_error",
    "inaccuracy": "mild_error",
}


def _question_for(primary: str | None, san: str | None, mover: str | None) -> str:
    move = san or "the played move"
    side = mover or "the player"
    if primary == "brilliant":
        return f"Why was {move} a sound sacrifice (or what compensation existed), and what happens if the opponent accepts or refuses?"
    if primary == "great":
        return f"Why did {move} matter, and which alternatives fail or are inferior among investigated candidates?"
    if primary == "miss":
        return f"What opportunity did {side} miss with {move}, and what concrete consequence followed?"
    if primary in ("blunder", "mistake"):
        return f"Why did {move} lose value, what was overlooked, and what was the strongest alternative?"
    if primary == "inaccuracy":
        return f"Why was {move} inferior to the established alternative, and does a familiar principle mislead here?"
    return f"What was the key chess consideration behind {move}?"


def _base_score(primary: str | None, es_loss: float | None, reasons: list[str]) -> float:
    score = {
        "brilliant": 12.0,
        "great": 11.0,
        "miss": 10.0,
        "blunder": 9.5,
        "mistake": 7.5,
        "inaccuracy": 4.0,
        "best": 2.0,
        "excellent": 1.5,
        "good": 1.0,
        "book": 0.5,
    }.get(primary or "", 1.0)
    if es_loss is not None:
        score += min(6.0, float(es_loss) * 8.0)
    joined = " ".join(reasons)
    if "mate" in joined:
        score += 2.0
    if "endgame" in joined or "opening" in joined:
        score += 1.0
    return score


def _perspective_boost(mover: str | None, perspective: str) -> float:
    if perspective == "observer" or not mover:
        return 0.0
    if mover == perspective:
        return 1.5
    return -0.5


def select_instructional_moments(
    review_report: dict[str, Any],
    *,
    perspective: str = "observer",
    max_moments: int = 6,
    personalization: dict[str, Any] | None = None,
    prioritize_ply: int | None = None,
    game: dict[str, Any] | None = None,
    mainline_uci: list[str] | None = None,
    start_fen: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return (moments, episodes, compact_evidence)."""
    compact = compact_review_evidence(
        review_report,
        game=game,
        mainline_uci=mainline_uci,
        start_fen=start_fen,
    )
    moves = compact.get("moves") or []
    crit_plies = {int(c["ply"]) for c in (compact.get("critical_moments") or []) if c.get("ply") is not None}
    recurring = set((personalization or {}).get("recurring_themes") or [])

    scored: list[tuple[float, dict[str, Any], list[str]]] = []
    for m in moves:
        ply = m.get("ply")
        if ply is None:
            continue
        primary = m.get("primary")
        reasons = list(m.get("reasons") or [])
        selection_reasons: list[str] = []
        score = _base_score(primary, m.get("es_loss"), reasons)
        score += _perspective_boost(m.get("mover"), perspective)
        if int(ply) in crit_plies:
            score += 2.0
            selection_reasons.append("game_review_critical_moment")
        theme = THEME_TAGS.get(primary or "")
        if theme:
            selection_reasons.append(theme)
        if primary in ("brilliant", "great", "miss", "blunder", "mistake"):
            selection_reasons.append(f"classification:{primary}")
        if prioritize_ply is not None and int(ply) == int(prioritize_ply):
            score += 20.0
            selection_reasons.append("user_selected_reviewed_move")
        # Personalization: boost moments matching recurring themes (still evidence-gated).
        # Themes must already appear in review reason codes / labels — never invent weaknesses.
        detail = " ".join(reasons).lower()
        label = (primary or "").lower()
        for theme_key in recurring:
            key = str(theme_key).lower().replace("-", "_")
            key_spaced = key.replace("_", " ")
            if (
                key in detail
                or key_spaced in detail
                or key in label
                or key_spaced in label
                or (key in ("blunder", "mistake", "miss", "tactics", "king_safety") and primary in ("blunder", "mistake", "miss"))
                or (key in ("opening", "development") and "opening" in detail)
                or (key in ("endgame", "conversion") and "endgame" in detail)
            ):
                score += 1.25
                selection_reasons.append(f"personalization_theme:{theme_key}")
        depth = str((personalization or {}).get("explanation_depth") or "").lower()
        if depth == "brief" and primary in ("inaccuracy", "good", "excellent"):
            score *= 0.7
            selection_reasons.append("personalization_depth:brief_deprioritize_mild")
        elif depth == "deep" and primary in ("brilliant", "great", "miss"):
            score += 0.75
            selection_reasons.append("personalization_depth:deep_boost_exceptional")
        # Deprioritize pure book / tiny-loss successes unless exceptional.
        if primary == "book" and (m.get("es_loss") or 0) < 0.05:
            score *= 0.15
            if "residual_candidate" not in selection_reasons:
                selection_reasons = ["low_priority_book"]
        if primary in ("best", "excellent", "good") and int(ply) not in crit_plies:
            score *= 0.35
        # Skip residual book filler unless we are short on candidates later.
        if primary == "book" and int(ply) not in crit_plies and (m.get("es_loss") or 0) < 0.03:
            continue
        if not selection_reasons:
            selection_reasons.append("residual_candidate")
        scored.append((score, m, selection_reasons))

    scored.sort(key=lambda t: (-t[0], t[1].get("ply") or 0))

    # Diversity: avoid flooding with the same theme.
    selected: list[tuple[dict[str, Any], list[str]]] = []
    theme_counts: dict[str, int] = {}
    for score, m, reasons in scored:
        if len(selected) >= max_moments:
            break
        theme = THEME_TAGS.get(m.get("primary") or "", "other")
        if theme_counts.get(theme, 0) >= 3 and theme in ("severe_error", "significant_error", "missed_opportunity"):
            continue
        # Skip near-duplicates already selected (same ply±1 same class).
        if any(
            abs(int(m["ply"]) - int(s[0]["ply"])) <= 1 and s[0].get("primary") == m.get("primary")
            for s in selected
        ):
            continue
        selected.append((m, reasons))
        theme_counts[theme] = theme_counts.get(theme, 0) + 1

    # Ensure prioritize_ply is included if present.
    if prioritize_ply is not None:
        if not any(int(m["ply"]) == int(prioritize_ply) for m, _ in selected):
            hit = next((m for m in moves if m.get("ply") == prioritize_ply), None)
            if hit:
                selected = [(hit, ["user_selected_reviewed_move"])] + selected
                selected = selected[:max_moments]

    selected.sort(key=lambda t: int(t[0].get("ply") or 0))

    moments: list[dict[str, Any]] = []
    for idx, (m, reasons) in enumerate(selected):
        ply = int(m["ply"])
        full = (compact.get("move_by_ply") or {}).get(ply) or m
        moments.append(
            moment_stub(
                moment_id=f"m{idx}_{ply}",
                ply=ply,
                san=m.get("san"),
                mover=m.get("mover"),
                classification=m.get("primary"),
                reason_codes=list(m.get("reasons") or []),
                node_id=m.get("node_id"),
                position_key=None,
                question=_question_for(m.get("primary"), m.get("san"), m.get("mover")),
                selection_reasons=reasons,
                review_snapshot={
                    "primary": m.get("primary"),
                    "ordinary": m.get("ordinary"),
                    "es_loss": m.get("es_loss"),
                    "best_alt_san": m.get("best_alt_san"),
                    "best_alt_pv_san": m.get("best_alt_pv_san"),
                    "uncertainty": m.get("uncertainty"),
                    "book": m.get("book"),
                    "raw": {
                        "sacrifice": full.get("sacrifice"),
                        "great": full.get("great"),
                        "miss": full.get("miss"),
                    }
                    if isinstance(full, dict)
                    else {},
                },
            )
        )

    episodes = _group_episodes(moments)
    return moments, episodes, compact


def _group_episodes(moments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not moments:
        return []
    episodes: list[dict[str, Any]] = []
    current = {
        "episode_id": "e0",
        "title": None,
        "moment_ids": [moments[0]["moment_id"]],
        "plies": [moments[0]["ply"]],
        "theme": THEME_TAGS.get(moments[0].get("classification_label") or "", "mixed"),
    }
    for m in moments[1:]:
        if int(m["ply"]) - int(current["plies"][-1]) <= 2:
            current["moment_ids"].append(m["moment_id"])
            current["plies"].append(m["ply"])
        else:
            current["title"] = _episode_title(current)
            episodes.append(current)
            current = {
                "episode_id": f"e{len(episodes)}",
                "title": None,
                "moment_ids": [m["moment_id"]],
                "plies": [m["ply"]],
                "theme": THEME_TAGS.get(m.get("classification_label") or "", "mixed"),
            }
    current["title"] = _episode_title(current)
    episodes.append(current)
    return episodes


def _episode_title(ep: dict[str, Any]) -> str:
    plies = ep.get("plies") or []
    theme = ep.get("theme") or "mixed"
    if len(plies) == 1:
        return f"Ply {plies[0]} ({theme})"
    return f"Plies {plies[0]}–{plies[-1]} ({theme})"

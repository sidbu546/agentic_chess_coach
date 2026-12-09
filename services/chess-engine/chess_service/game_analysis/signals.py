"""Deterministic critical-moment candidate signals (not pedagogical rankings)."""
from __future__ import annotations

from typing import Any

from .evidence import PlyEvidence


def _cp(score: dict[str, Any] | None) -> int | None:
    if not score or score.get("type") != "cp":
        return None
    try:
        return int(score["value"])
    except (KeyError, TypeError, ValueError):
        return None


def _is_mate(score: dict[str, Any] | None) -> bool:
    return bool(score and score.get("type") == "mate")


def collect_signals(ev: PlyEvidence, *, prev: PlyEvidence | None, deepen_cp: int) -> list[dict[str, Any]]:
    """Emit established vs heuristic candidate signals for a ply (parent position)."""
    out: list[dict[str, Any]] = []
    pa = ev.played_assessment
    if pa and pa.cp_loss_estimate is not None and pa.cp_loss_estimate >= deepen_cp:
        out.append(
            {
                "kind": "move_quality_gap",
                "strength": "established" if pa.kind in ("multipv_rank", "root_restricted") else "heuristic",
                "ply": ev.ply,
                "cp_loss_estimate": pa.cp_loss_estimate,
                "note": pa.note,
            }
        )
    if pa and pa.kind == "root_restricted" and pa.note and "absent from MultiPV" in (pa.note or ""):
        out.append(
            {
                "kind": "played_outside_multipv",
                "strength": "established",
                "ply": ev.ply,
            }
        )
    if pa and (_is_mate(pa.best_score) or _is_mate(pa.played_score)):
        out.append({"kind": "mate_related", "strength": "established", "ply": ev.ply})

    if prev and prev.evaluation and ev.evaluation:
        a, b = _cp(prev.evaluation), _cp(ev.evaluation)
        if a is not None and b is not None and abs(a - b) >= deepen_cp:
            out.append(
                {
                    "kind": "evaluation_swing",
                    "strength": "heuristic",
                    "ply": ev.ply,
                    "from_cp": a,
                    "to_cp": b,
                }
            )

    if ev.opening and ev.opening.get("transition"):
        out.append({"kind": "opening_transition", "strength": "established", "ply": ev.ply, "detail": ev.opening.get("transition")})
    if ev.endgame and ev.endgame.get("entered"):
        out.append({"kind": "endgame_transition", "strength": "established", "ply": ev.ply})

    # Material-changing heuristic from played move SAN.
    san = ev.played_move_san or ""
    if "x" in san:
        out.append({"kind": "material_changing", "strength": "heuristic", "ply": ev.ply, "san": san})
    if san.endswith("#") or san.endswith("+"):
        out.append({"kind": "forcing_check", "strength": "heuristic", "ply": ev.ply, "san": san})

    # Competing candidates near equality (heuristic decision point).
    cps = [_cp(c.score) for c in ev.candidates[:3]]
    cps = [c for c in cps if c is not None]
    if len(cps) >= 2 and max(cps) - min(cps) <= 30:
        out.append({"kind": "competing_candidates", "strength": "heuristic", "ply": ev.ply})

    for lim in ev.limitations:
        if "uncertain" in lim or "incomplete" in lim:
            out.append({"kind": "uncertain_evidence", "strength": "established", "ply": ev.ply, "detail": lim})
            break
    return out


def rank_critical_moments(plies: dict[int, PlyEvidence]) -> list[dict[str, Any]]:
    """Flatten signals without inventing pedagogical weights."""
    moments: list[dict[str, Any]] = []
    for ply in sorted(plies):
        for sig in plies[ply].critical_signals:
            moments.append({**sig, "position_key": plies[ply].position_key, "node_id": plies[ply].node_id})
    # Stable order: established first, then by |cp_loss|, then ply.
    def sort_key(m: dict[str, Any]):
        est = 0 if m.get("strength") == "established" else 1
        loss = -int(m.get("cp_loss_estimate") or 0)
        return (est, loss, int(m.get("ply") or 0))

    moments.sort(key=sort_key)
    return moments

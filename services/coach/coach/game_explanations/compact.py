"""Compact Game Review evidence for explanation context (Phase 9C).

Does not reconstruct from UI text. Accepts structured review_report (+ optional plies).
"""
from __future__ import annotations

from typing import Any


def compact_review_evidence(
    review_report: dict[str, Any],
    *,
    game: dict[str, Any] | None = None,
    mainline_uci: list[str] | None = None,
    start_fen: str | None = None,
) -> dict[str, Any]:
    """Build a compact, LLM-safe evidence pack from a Game Review report."""
    moves = list(review_report.get("moves") or [])
    critical = list(review_report.get("critical_moments") or [])
    eval_series = list(review_report.get("evaluation_series") or [])
    counts = (review_report.get("classification_counts") or {}).get("total") or {}
    opening = review_report.get("opening") or {}
    accuracy = review_report.get("accuracy") or {}

    move_by_ply = {int(m["ply"]): m for m in moves if "ply" in m}
    compact_moves = []
    for m in moves:
        compact_moves.append(
            {
                "ply": m.get("ply"),
                "san": m.get("played_san") or m.get("san"),
                "uci": m.get("played_uci") or m.get("uci"),
                "mover": m.get("mover"),
                "primary": m.get("primary"),
                "ordinary": m.get("ordinary"),
                "es_loss": m.get("expected_score_loss"),
                "reasons": (m.get("reason_codes") or [])[:4],
                "book": bool(m.get("book")),
                "node_id": m.get("node_id"),
                "best_alt_san": (m.get("best_alternative") or {}).get("san"),
                "best_alt_uci": (m.get("best_alternative") or {}).get("uci"),
                "best_alt_pv_san": ((m.get("best_alternative") or {}).get("pv_san") or [])[:6],
                "completeness": m.get("completeness"),
                "uncertainty": (m.get("uncertainty") or [])[:3],
            }
        )

    traj = []
    for pt in eval_series:
        ev = pt.get("evaluation") or {}
        traj.append(
            {
                "ply": pt.get("ply"),
                "display_pawns": ev.get("display_pawns"),
                "kind": ev.get("kind"),
                "classification": pt.get("classification"),
                "missing": bool(pt.get("missing")),
            }
        )

    headers = (game or {}).get("headers") or review_report.get("headers") or {}
    return {
        "game_id": (game or {}).get("game_id") or review_report.get("game_id"),
        "revision_id": (game or {}).get("revision_id") or review_report.get("revision_id"),
        "start_fen": start_fen
        or (game or {}).get("start_fen")
        or "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "mainline_uci": list(mainline_uci or (game or {}).get("mainline_uci") or []),
        "headers": headers,
        "result": review_report.get("result") or headers.get("Result"),
        "opening": {"name": opening.get("name"), "eco": opening.get("eco"), "ply": opening.get("ply")},
        "methodology_version": review_report.get("methodology_version"),
        "accuracy": {
            "white": (accuracy.get("white") or {}).get("accuracy")
            if isinstance(accuracy.get("white"), dict)
            else (review_report.get("white") or {}).get("accuracy"),
            "black": (accuracy.get("black") or {}).get("accuracy")
            if isinstance(accuracy.get("black"), dict)
            else (review_report.get("black") or {}).get("accuracy"),
            "sufficient_white": (accuracy.get("white") or {}).get("sufficient")
            if isinstance(accuracy.get("white"), dict)
            else None,
            "sufficient_black": (accuracy.get("black") or {}).get("sufficient")
            if isinstance(accuracy.get("black"), dict)
            else None,
            "methodology": accuracy.get("methodology_version") or "knightlife.accuracy.v1",
        },
        "classification_counts": counts
        or {
            "white": (review_report.get("white") or {}).get("classification_counts"),
            "black": (review_report.get("black") or {}).get("classification_counts"),
        },
        "evidence_coverage": review_report.get("evidence_coverage"),
        "critical_moments": [
            {
                "ply": c.get("ply"),
                "san": c.get("san"),
                "classification": c.get("classification"),
                "reasons": (c.get("reason_codes") or [])[:3],
                "node_id": c.get("node_id"),
                "kind": c.get("kind"),
            }
            for c in critical[:24]
        ],
        "moves": compact_moves,
        "evaluation_trajectory": traj,
        "move_by_ply": move_by_ply,
        "limitations": list(review_report.get("limitations") or [])[:12],
        "analysis_config": review_report.get("analysis_config") or review_report.get("config"),
        "engine": review_report.get("engine"),
    }


def overview_text(compact: dict[str, Any], *, perspective: str) -> str:
    opening = compact.get("opening") or {}
    acc = compact.get("accuracy") or {}
    n = len(compact.get("moves") or [])
    parts = [
        f"Game result: {compact.get('result') or '*'}.",
        f"Opening: {opening.get('name') or 'unknown'} ({opening.get('eco') or '—'}).",
        f"Plies assessed: {n}.",
        f"Accuracy (methodology {acc.get('methodology')}): "
        f"White {acc.get('white')}, Black {acc.get('black')}.",
        f"Reviewer perspective: {perspective}.",
        "Classification labels are evidence signals only; investigate mechanisms before teaching them as fact.",
    ]
    return " ".join(parts)

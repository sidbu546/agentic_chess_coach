"""Structured Game Review report derived from GameAnalysisResult (Phase 9B)."""
from __future__ import annotations

from typing import Any

import chess

from .accuracy import aggregate_accuracy
from .classify import MoveClassification, classify_game
from .document import ValidatedGameDocument
from .evidence import GameAnalysisResult, PlyEvidence
from .methodology import (
    EVAL_GRAPH_CP_CLIP,
    EVAL_GRAPH_MATE_PAWNS,
    METHODOLOGY_VERSION,
    expected_score,
    score_to_mover_cp,
)


VISIBLE = (
    "brilliant",
    "great",
    "best",
    "excellent",
    "good",
    "inaccuracy",
    "mistake",
    "miss",
    "blunder",
    "book",
)


def _eval_point(score: dict[str, Any] | None) -> dict[str, Any] | None:
    """White-relative graph point. Mate encoded separately; cp clipped for display."""
    if not score:
        return None
    if score.get("type") == "mate":
        mate = int(score["value"])
        # White POV already in our evidence evaluation field.
        display = EVAL_GRAPH_MATE_PAWNS if mate > 0 else -EVAL_GRAPH_MATE_PAWNS
        return {"kind": "mate", "mate": mate, "display_pawns": display, "raw": score}
    if score.get("type") == "cp":
        cp = int(score["value"])
        clipped = max(-EVAL_GRAPH_CP_CLIP, min(EVAL_GRAPH_CP_CLIP, cp))
        return {"kind": "cp", "cp": cp, "display_pawns": clipped / 100.0, "raw": score}
    return {"kind": "unknown", "raw": score}


def _count_classes(classifications: dict[int, MoveClassification], side_by_ply: dict[int, str]) -> dict[str, Any]:
    empty = {k: 0 for k in VISIBLE}
    empty["unclassified"] = 0
    by_side = {"white": dict(empty), "black": dict(empty), "total": dict(empty)}
    for ply, c in classifications.items():
        side = side_by_ply.get(ply, "white")
        key = c.primary if c.primary in empty else "unclassified"
        by_side[side][key] += 1
        by_side["total"][key] += 1
    return by_side


def _critical_from_classes(
    classifications: dict[int, MoveClassification],
    plies: dict[int, PlyEvidence],
    *,
    limit: int = 24,
) -> list[dict[str, Any]]:
    """Bounded critical moments from exceptional / severe classifications + signals."""
    priority = {
        "brilliant": 0,
        "great": 1,
        "miss": 2,
        "blunder": 3,
        "mistake": 4,
        "inaccuracy": 5,
    }
    items: list[dict[str, Any]] = []
    for ply, c in classifications.items():
        if c.primary not in priority and c.primary not in ("book",):
            # Still include established mate / outcome signals from ply evidence.
            ev = plies.get(ply)
            if not ev:
                continue
            for sig in ev.critical_signals:
                if sig.get("kind") in ("mate_related", "opening_transition", "endgame_transition") and sig.get("strength") == "established":
                    items.append(
                        {
                            "ply": ply,
                            "kind": sig["kind"],
                            "strength": "established",
                            "classification": c.primary,
                            "san": ev.played_move_san,
                            "node_id": ev.node_id,
                            "position_key": ev.position_key,
                            "reason_codes": c.reason_codes[:3],
                        }
                    )
            continue
        if c.primary in priority:
            ev = plies[ply]
            items.append(
                {
                    "ply": ply,
                    "kind": f"classification:{c.primary}",
                    "strength": "established",
                    "classification": c.primary,
                    "san": ev.played_move_san,
                    "node_id": ev.node_id,
                    "position_key": ev.position_key,
                    "expected_score_loss": c.expected_score_loss,
                    "reason_codes": c.reason_codes[:4],
                }
            )

    # Deduplicate adjacent same-kind tactical falls (keep first of a run).
    items.sort(key=lambda m: (priority.get(m.get("classification") or "", 9), int(m["ply"])))
    filtered: list[dict[str, Any]] = []
    last_ply = -99
    last_cls = None
    for m in items:
        ply = int(m["ply"])
        cls = m.get("classification")
        if cls == last_cls and ply - last_ply <= 1 and cls in ("blunder", "mistake", "inaccuracy"):
            continue
        filtered.append(m)
        last_ply, last_cls = ply, cls
        if len(filtered) >= limit:
            break
    return filtered


def build_boards_for_plies(doc: ValidatedGameDocument, plies: dict[int, PlyEvidence]) -> dict[int, chess.Board]:
    from ..rules.board import build_board

    out: dict[int, chess.Board] = {}
    for ply, ev in plies.items():
        pref = ev.position
        try:
            out[ply] = build_board(pref.get("start_fen"), pref.get("moves") or [])
        except Exception:
            try:
                out[ply] = chess.Board(ev.fen)
            except ValueError:
                continue
    return out


def build_game_review_report(
    result: GameAnalysisResult,
    doc: ValidatedGameDocument,
    *,
    classifications: dict[int, MoveClassification] | None = None,
) -> dict[str, Any]:
    boards = build_boards_for_plies(doc, result.plies)
    classifications = classifications or classify_game(result.plies, boards=boards)
    side_by_ply = {p: result.plies[p].side_to_move for p in result.plies}
    accuracy = aggregate_accuracy(classifications, side_to_move_by_ply=side_by_ply)
    counts = _count_classes(classifications, side_by_ply)

    eval_series = []
    for ply in sorted(result.plies):
        ev = result.plies[ply]
        pt = _eval_point(ev.evaluation)
        eval_series.append(
            {
                "ply": ply,
                "node_id": ev.node_id,
                "position_key": ev.position_key,
                "evaluation": pt,
                "missing": pt is None,
                "classification": classifications[ply].primary if ply in classifications else None,
            }
        )

    # Opening identity: deepest named along game.
    opening_identity = None
    for ply in sorted(result.plies):
        op = result.plies[ply].opening
        if op and op.get("name"):
            opening_identity = {"name": op.get("name"), "eco": op.get("eco"), "ply": ply}

    moves = []
    for ply in sorted(classifications):
        c = classifications[ply]
        ev = result.plies[ply]
        moves.append(
            {
                **c.as_wire(),
                "played_san": ev.played_move_san,
                "played_uci": ev.played_move_uci,
                "mover": ev.side_to_move,
                "node_id": ev.node_id,
                "fen": ev.fen,
                "search": ev.search,
                "completeness": ev.completeness,
            }
        )

    classified = sum(1 for c in classifications.values() if c.primary != "unclassified")
    total = len(classifications)

    return {
        "schema": "game_review_report",
        "methodology_version": METHODOLOGY_VERSION,
        "game_id": result.game_id,
        "revision_id": result.revision_id,
        "branch_id": result.branch_id,
        "analysis_job_config_id": result.config_id,
        "analysis_config": result.config,
        "engine": result.engine,
        "headers": doc.headers,
        "result": doc.result,
        "result_source": "pgn_or_request",
        "opening": opening_identity,
        "status": result.status,
        "white": {
            "accuracy": accuracy["white"].get("accuracy"),
            "accuracy_sufficient": accuracy["white"].get("sufficient"),
            "classification_counts": counts["white"],
            "mean_expected_score_loss": accuracy["white"].get("mean_expected_score_loss"),
            "mean_cp_loss": accuracy["white"].get("mean_cp_loss"),
        },
        "black": {
            "accuracy": accuracy["black"].get("accuracy"),
            "accuracy_sufficient": accuracy["black"].get("sufficient"),
            "classification_counts": counts["black"],
            "mean_expected_score_loss": accuracy["black"].get("mean_expected_score_loss"),
            "mean_cp_loss": accuracy["black"].get("mean_cp_loss"),
        },
        "accuracy": accuracy,
        "classification_counts": counts,
        "evidence_coverage": {
            "moves_assessed": total,
            "classified": classified,
            "unclassified": total - classified,
            "coverage_ratio": round(classified / total, 4) if total else None,
        },
        "evaluation_series": eval_series,
        "moves": moves,
        "critical_moments": _critical_from_classes(classifications, result.plies),
        "legacy_critical_moments": result.critical_moments,
        "diagnostics": {
            **result.diagnostics,
            "methodology_version": METHODOLOGY_VERSION,
        },
        "limitations": [
            "In-memory analysis jobs are lost on service restart",
            "Interactive Stockfish eval may differ from stored review eval",
            "Brilliant limited to conservative sacrifice-based eligibility",
            "No rating-conditioned expected-points model",
            "Opening book requires catalog edge evidence",
            "Not Chess.com or En Croissant classification-equivalent",
        ],
    }

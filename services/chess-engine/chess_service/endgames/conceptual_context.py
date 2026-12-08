"""Endgame context package and question-specific projections (Phase 8B).

Rich internal packages stay available; prompt-facing projections stay compact.
Zero mandatory LLM / Stockfish. Tablebase optional and question-dependent.
"""
from __future__ import annotations

import time
from typing import Any

import chess

from ..rules.board import IllegalHistoryMove, InvalidFen, build_board
from ..rules.status import game_status
from .budget import ProbeBudget
from .knowledge.library_v1 import library_stats
from .knowledge.maneuvers import assess_candidates, generate_candidates
from .knowledge.positions import get_position
from .knowledge.progress import assess_technique_progress
from .knowledge.retrieve import retrieve_techniques
from .knowledge.trajectories import get_trajectory, trajectories_for_technique, validate_trajectory
from .recognition.bundle import recognize_endgame

QUESTION_PROJECTIONS = (
    "material_factual",
    "general_technique",
    "named_theoretical",
    "position_technique",
    "outcome_inquiry",
    "candidate_comparison",
    "defensive_technique",
    "endgame_transition",
)


def _board_from_request(position: dict[str, Any] | None) -> chess.Board | None:
    if not position:
        return None
    try:
        return build_board(position.get("start_fen"), position.get("moves") or [])
    except (InvalidFen, IllegalHistoryMove, ValueError):
        return None


def _optional_tablebase(
    board: chess.Board,
    *,
    want: bool,
    budget: ProbeBudget,
) -> dict[str, Any] | None:
    if not want:
        return None
    # Lazy import to avoid cycles
    from .service import probe_position_outcome

    return probe_position_outcome(board, budget)


def probe_position_outcome_thin(board: chess.Board, budget: ProbeBudget) -> dict[str, Any]:
    """Thin WDL-focused probe for candidate assessment; reuses shared budget."""
    from .service import probe_position_outcome

    return probe_position_outcome(board, budget)


def build_endgame_context(
    *,
    position: dict[str, Any] | None = None,
    projection: str = "position_technique",
    question_text: str = "",
    requested_technique_ids: list[str] | None = None,
    requested_position_id: str | None = None,
    include_tablebase: bool = False,
    include_candidates: bool = False,
    include_trajectories: bool = True,
    compact: bool = True,
    max_probes: int = 8,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    if projection not in QUESTION_PROJECTIONS:
        projection = "position_technique"

    board = _board_from_request(position)
    errors: list[str] = []
    if position and board is None:
        errors.append("invalid_position")

    # Requested theoretical reference position (separate from displayed board)
    requested_ref = get_position(requested_position_id) if requested_position_id else None

    recognition = recognize_endgame(board) if board is not None else None
    retrieval = retrieve_techniques(
        board,
        question_text=question_text,
        requested_technique_ids=requested_technique_ids,
        projection=projection,
    )

    # Avoid TB for pure conceptual questions
    want_tb = include_tablebase and projection in (
        "outcome_inquiry",
        "candidate_comparison",
        "position_technique",
        "defensive_technique",
    )
    if projection in ("general_technique", "named_theoretical", "material_factual"):
        want_tb = False

    budget = ProbeBudget(max_probes=max_probes)
    tb_evidence = None
    if board is not None and want_tb:
        tb_evidence = _optional_tablebase(board, want=True, budget=budget)

    # Milestone assessment for top applicable techniques
    progress_blocks: list[dict[str, Any]] = []
    tech_ids: list[str] = []
    for bucket in (retrieval.displayed_board, retrieval.requested_reference, retrieval.general):
        for r in bucket:
            if r.technique.id not in tech_ids:
                tech_ids.append(r.technique.id)
    for tid in tech_ids[:4]:
        if board is None and projection != "general_technique":
            continue
        if board is not None:
            progress_blocks.append(assess_technique_progress(board, tid).to_wire())

    # Candidates (shared budget)
    candidate_block = None
    if include_candidates and board is not None and tech_ids:
        tid = tech_ids[0]
        if projection == "candidate_comparison" or include_candidates:
            candidate_block = assess_candidates(
                board,
                tid,
                budget=budget,
                include_tablebase=want_tb,
                probe_fn=probe_position_outcome_thin if want_tb else None,
                limit=6,
            )

    # Trajectories
    traj_blocks: list[dict[str, Any]] = []
    if include_trajectories:
        for tid in tech_ids[:3]:
            for tr in trajectories_for_technique(tid)[:2]:
                errs = validate_trajectory(tr)
                wire = tr.to_wire()
                wire["replay_errors"] = errs
                wire["legal_replay_ok"] = not errs
                traj_blocks.append(wire)
        if requested_ref and requested_ref.technique_ids:
            for tid in requested_ref.technique_ids[:2]:
                for tr in trajectories_for_technique(tid)[:1]:
                    if tr.id not in {t["id"] for t in traj_blocks}:
                        wire = tr.to_wire()
                        errs = validate_trajectory(tr)
                        wire["replay_errors"] = errs
                        wire["legal_replay_ok"] = not errs
                        traj_blocks.append(wire)

    status = None
    if board is not None:
        try:
            st = game_status(board)
            status = {
                "state": st.state,
                "is_game_over": st.is_game_over,
                "in_check": st.in_check,
                "winner": None if st.winner is None else ("white" if st.winner else "black"),
                "claimable_draws": list(st.claimable_draws),
            }
        except Exception:
            status = None

    rich = {
        "schema": "endgame_context_v8b",
        "projection": projection,
        "errors": errors,
        "displayed_position": {
            "fen": board.fen() if board else None,
            "piece_count": len(board.piece_map()) if board else None,
            "side_to_move": ("white" if board.turn == chess.WHITE else "black") if board else None,
            "game_status": status,
        },
        "requested_theoretical_reference": requested_ref.to_wire() if requested_ref else None,
        "recognition": recognition.to_wire() if recognition else None,
        "retrieval": retrieval.to_wire(compact=compact),
        "milestones": progress_blocks,
        "tablebase": tb_evidence,
        "candidates": candidate_block,
        "trajectories": traj_blocks if include_trajectories else [],
        "uncertainty": [
            "Recognition ≠ theoretical outcome.",
            "Named pattern ≠ tablebase WDL.",
            "WDL preservation ≠ unconditional actual-game win under 50-move rules.",
            "Actual-clock interpretation for DTZ remains unresolved unless history is complete.",
            "Incomplete move coverage cannot establish uniqueness.",
        ],
        "provenance_policy": {
            "library": library_stats(),
            "notes": [
                "Mechanical legality and WDL agreement do not prove a technique explanation is correct.",
                "Provenance types are record-level; do not invent citations or expert review.",
            ],
        },
        "timings_ms": {},
        "probe_budget": budget.to_wire(),
    }

    elapsed = (time.perf_counter() - t0) * 1000
    rich["timings_ms"]["total"] = round(elapsed, 3)

    if compact:
        return compact_projection(rich, projection)
    return rich


def compact_projection(rich: dict[str, Any], projection: str) -> dict[str, Any]:
    """Prompt-facing compact package — not the entire library."""
    base = {
        "schema": "endgame_context_prompt_v8b",
        "projection": projection,
        "displayed_position": rich.get("displayed_position"),
        "requested_theoretical_reference": rich.get("requested_theoretical_reference"),
        "uncertainty": rich.get("uncertainty"),
        "timings_ms": rich.get("timings_ms"),
        "probe_budget": rich.get("probe_budget"),
        "errors": rich.get("errors"),
    }
    recog = rich.get("recognition") or {}
    if projection == "material_factual":
        base["signature"] = recog.get("signature")
        base["roles"] = recog.get("roles")
        base["opposition"] = recog.get("opposition")
        return base

    if projection == "general_technique":
        base["techniques"] = (rich.get("retrieval") or {}).get("general") or (
            rich.get("retrieval") or {}
        ).get("requested_reference")
        base["trajectories"] = rich.get("trajectories")[:2]
        return base

    if projection == "named_theoretical":
        base["requested"] = (rich.get("retrieval") or {}).get("requested_reference")
        base["reference_position"] = rich.get("requested_theoretical_reference")
        base["board_match"] = {
            "patterns": [
                p
                for p in (recog.get("patterns") or [])
                if p.get("tier") in ("exact_canonical", "verified_pattern", "related_geometry")
            ][:6]
        }
        return base

    if projection == "outcome_inquiry":
        base["signature"] = recog.get("signature")
        base["tablebase"] = rich.get("tablebase")
        base["patterns"] = (recog.get("patterns") or [])[:4]
        base["note"] = "Outcome from tablebase when available; otherwise unresolved."
        return base

    if projection == "candidate_comparison":
        base["candidates"] = rich.get("candidates")
        base["milestones"] = rich.get("milestones")
        base["tablebase"] = rich.get("tablebase")
        return base

    if projection == "defensive_technique":
        techs = (rich.get("retrieval") or {}).get("displayed_board") or []
        base["techniques"] = techs[:3]
        base["defensive_resources"] = []
        for t in techs[:3]:
            tech = t.get("technique") or {}
            base["defensive_resources"].extend(tech.get("defensive_resources") or [])
        base["candidates"] = rich.get("candidates")
        base["uncertainty"] = rich.get("uncertainty")
        return base

    if projection == "endgame_transition":
        base["signature"] = recog.get("signature")
        base["related"] = [
            r
            for r in ((rich.get("retrieval") or {}).get("displayed_board") or [])
            if r.get("kind") in ("related_investigation", "future_transition")
        ][:4]
        base["note"] = "Potential future techniques after transitions — not current claims."
        return base

    # position_technique default
    base["signature"] = recog.get("signature")
    base["roles"] = recog.get("roles")
    base["patterns"] = [
        p
        for p in (recog.get("patterns") or [])
        if p.get("tier") != "no_match"
    ][:8]
    base["techniques"] = ((rich.get("retrieval") or {}).get("displayed_board") or [])[:4]
    base["milestones"] = rich.get("milestones")
    base["tablebase"] = rich.get("tablebase")
    base["trajectories"] = rich.get("trajectories")[:3]
    base["limitations"] = recog.get("limitations")
    return base

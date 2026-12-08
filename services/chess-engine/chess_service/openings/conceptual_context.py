"""Compact conceptual opening context projections (Phase 7B).

Preserves rich internal evidence while projecting question-specific slices for
future LLM consumption. Zero LLM / Stockfish calls.
"""
from __future__ import annotations

import json
import time
from typing import Any, Sequence

from .cache import FINGERPRINT_CACHE
from .context import opening_context
from .dve import dve_for_board, dve_from_fen
from .graph import get_graph, replay_sans
from .identity import identify_opening
from .keys import parse_pgn_moves
from .knowledge.retrieve import retrieve_concepts
from .trajectories import retrieve_trajectories, trajectory_with_dve

QUESTION_PROJECTIONS = (
    "opening_identification",
    "general_opening_explanation",
    "variation_explanation",
    "variation_comparison",
    "structure_and_plan",
    "opening_recommendation",
    "position_specific_investigation",
)


def _hanging_count(hanging: Any) -> int | None:
    if isinstance(hanging, list):
        return len(hanging)
    if isinstance(hanging, dict):
        inner = hanging.get("hanging")
        if isinstance(inner, list):
            return len(inner)
        return len(hanging)
    return None


def _compact_dve(dve: dict[str, Any] | None) -> dict[str, Any] | None:
    if not dve:
        return None
    # Fingerprint-shaped DVE
    if "structure" in dve and "piece_map" in dve:
        return {
            "position_key": dve.get("position_key"),
            "turn": dve.get("turn"),
            "structure_lite": {
                "pawn_islands_white": (dve.get("structure") or {}).get("pawn_islands_white"),
                "pawn_islands_black": (dve.get("structure") or {}).get("pawn_islands_black"),
            },
            "kings": dve.get("kings"),
            "material_summary": dve.get("material_summary"),
            "legal_pawn_advances_sample": (dve.get("legal_pawn_advances_sample") or [])[:6],
            "hanging_count": _hanging_count(dve.get("hanging")),
            "epistemic_caution": dve.get("epistemic_caution"),
        }
    return {"keys": sorted(dve.keys())[:12]}


def _select_concepts(retrieved: dict[str, Any], projection: str) -> dict[str, Any]:
    applicable = retrieved.get("applicable") or []
    suppressed = retrieved.get("suppressed") or []

    def band_filter(bands: set[str], limit: int) -> list:
        return [c for c in applicable if (c.get("concept") or {}).get("applicability_band") in bands][:limit]

    if projection == "opening_identification":
        selected = [c for c in applicable if (c.get("concept") or {}).get("scope") in {"opening_family", "variation"}][:4]
    elif projection == "general_opening_explanation":
        selected = band_filter({"opening_description", "future_typical"}, 6)
    elif projection == "variation_explanation":
        selected = [c for c in applicable if (c.get("concept") or {}).get("scope") == "variation"][:4]
        selected += [c for c in applicable if (c.get("concept") or {}).get("scope") == "opening_family"][:2]
    elif projection == "variation_comparison":
        selected = applicable[:8]
    elif projection == "structure_and_plan":
        selected = [
            c
            for c in applicable
            if (c.get("concept") or {}).get("scope") in {"structure", "conditional_plan", "opening_family", "variation"}
            or (c.get("band") == "current_board")
        ][:8]
        selected += band_filter({"future_typical", "opening_description"}, 4)
    elif projection == "opening_recommendation":
        selected = band_filter({"opening_description"}, 5)
    else:  # position_specific_investigation
        selected = [c for c in applicable if c.get("status") == "applicable"][:6]
        selected += [c for c in applicable if c.get("status") == "future_typical"][:3]

    # Dedup by concept id
    seen: set[str] = set()
    out = []
    for c in selected:
        cid = (c.get("concept") or {}).get("id")
        if cid and cid not in seen:
            seen.add(cid)
            out.append(c)
    return {
        "selected": out,
        "suppressed_sample": suppressed[:4],
        "structures": retrieved.get("structures") or [],
        "family_ids": retrieved.get("family_ids") or [],
        "notes": retrieved.get("notes") or [],
    }


def conceptual_opening_context(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
    pgn: str | None = None,
    question: str | None = None,
    projection: str = "general_opening_explanation",
    include_trajectories: bool = True,
    include_base_7a: bool = False,
    include_dve_compact: bool = True,
) -> dict[str, Any]:
    """Build a compact Phase 7B conceptual context package."""
    t0 = time.perf_counter()
    if projection not in QUESTION_PROJECTIONS:
        projection = "general_opening_explanation"

    graph = get_graph()
    if pgn and sans is None:
        sans = parse_pgn_moves(pgn)

    state = identify_opening(fen=fen, sans=sans, graph=graph)
    retrieved = retrieve_concepts(fen=fen, sans=sans, question=question, state=state, graph=graph)
    concept_slice = _select_concepts(retrieved, projection)

    traj_block = None
    if include_trajectories and projection in {
        "general_opening_explanation",
        "variation_explanation",
        "variation_comparison",
        "structure_and_plan",
        "position_specific_investigation",
    }:
        traj = retrieve_trajectories(
            state=state,
            family_ids=concept_slice["family_ids"],
            graph=graph,
            max_catalog=2,
            max_curated=2,
        )
        # Keep trajectories compact: omit full peer DVE unless investigation projection
        raw = traj["trajectories"][:3]
        if projection == "position_specific_investigation":
            traj_list = [trajectory_with_dve(t) for t in raw]
        else:
            traj_list = [
                {
                    "kind": t.get("kind"),
                    "label": t.get("label"),
                    "sans_from_start": t.get("sans_from_start"),
                    "provenance": t.get("provenance"),
                    "start_structures": t.get("start_structures"),
                    "end_structures": t.get("end_structures"),
                    "structural_changes": t.get("structural_changes"),
                    "validated": t.get("validated"),
                    "notes": t.get("notes"),
                }
                for t in raw
            ]
        traj_block = {
            "counts": traj["counts"],
            "notes": traj["notes"],
            "trajectories": traj_list,
        }

    dve_compact = None
    if include_dve_compact:
        if sans is not None:
            board, _ = replay_sans(sans)
            dve_compact = _compact_dve(dve_for_board(board))
        elif fen:
            dve_compact = _compact_dve(dve_from_fen(fen))

    uncertainty: list[str] = []
    if state.identity_status == "unknown":
        uncertainty.append("Opening identity unknown in local catalog.")
    if state.coverage.kind == "outside_catalog_coverage":
        uncertainty.append("Position outside catalog coverage; family/variation concepts may be sparse.")
    if not concept_slice["selected"]:
        uncertainty.append("No activated conceptual records for this query; rely on DVE + identity only.")
    if any((c.get("concept") or {}).get("needs_live_investigation") for c in concept_slice["selected"]):
        uncertainty.append("Some selected concepts require live investigation before strong claims.")
    for c in concept_slice["selected"]:
        if (c.get("concept") or {}).get("validation_status") == "SOURCE_SUPPORTED_DRAFT":
            uncertainty.append("Selected concepts include SOURCE_SUPPORTED_DRAFT records (not expert-certified).")
            break

    payload: dict[str, Any] = {
        "schema": "conceptual_opening_context_v7b",
        "projection": projection,
        "question": question,
        "identity": {
            "status": state.identity_status,
            "mode": state.identification_mode,
            "exact": [
                {"name": h.name, "eco": h.eco, "entry_id": h.entry_id, "family_text": h.family}
                for h in state.exact_identities[:4]
            ],
            "last_historical": (
                {
                    "name": state.last_historical_match.name,
                    "eco": state.last_historical_match.eco,
                    "entry_id": state.last_historical_match.entry_id,
                }
                if state.last_historical_match
                else None
            ),
            "coverage": {
                "kind": state.coverage.kind,
                "represented": state.coverage.represented,
                "recorded_continuation_available": state.coverage.recorded_continuation_available,
            },
            "position_key": state.position_key,
            "caution": state.caution,
        },
        "family_ids": concept_slice["family_ids"],
        "structure_matches": concept_slice["structures"],
        "concepts": concept_slice["selected"],
        "suppressed_concepts": concept_slice["suppressed_sample"],
        "dve_compact": dve_compact,
        "trajectories": traj_block,
        "disconfirming_notes": [
            r
            for c in concept_slice["suppressed_sample"]
            for r in (c.get("reasons") or [])
        ][:8],
        "evidence_provenance": {
            "catalog": "lichess_chess_openings_cc0_pinned",
            "dve": "core_structure_and_relationships",
            "concepts": "phase7b_library_v1",
            "trajectories": "catalog_graph_and_curated_illustrative",
        },
        "uncertainty": uncertainty,
        "applicability_notes": concept_slice["notes"],
        "llm_calls": 0,
        "stockfish_searches": 0,
        "timing_ms": None,
        "fingerprint_cache": FINGERPRINT_CACHE.stats(),
    }

    if include_base_7a:
        # Full 7A package available on demand — not default for LLM projection
        base = opening_context(fen=fen, sans=sans, include_dve=True, include_recorded_continuations=False)
        payload["internal_7a_bytes"] = base.get("serialized_bytes")
        payload["phase_7a_available"] = True
    else:
        payload["phase_7a_available"] = False

    payload["timing_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    payload["serialized_bytes"] = len(json.dumps(payload, default=str))
    return payload


def measure_projection_sizes(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
) -> dict[str, Any]:
    sizes = {}
    for proj in QUESTION_PROJECTIONS:
        ctx = conceptual_opening_context(fen=fen, sans=sans, projection=proj)
        sizes[proj] = {
            "serialized_bytes": ctx["serialized_bytes"],
            "timing_ms": ctx["timing_ms"],
            "concept_count": len(ctx.get("concepts") or []),
        }
    base = opening_context(fen=fen, sans=sans)
    sizes["phase7a_full_opening_context"] = {
        "serialized_bytes": base["serialized_bytes"],
        "timing_ms": None,
    }
    return sizes

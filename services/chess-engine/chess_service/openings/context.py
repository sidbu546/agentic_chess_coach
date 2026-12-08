"""Assemble a compact opening_context package (Phase 7A foundation).

Full coach orchestration / intent routing belongs to Phase 7C.
"""
from __future__ import annotations

import json
from typing import Any, Sequence

from .cache import FINGERPRINT_CACHE
from .contrast import contrast_entries, find_entries_by_name_substr
from .dve import dve_along_entry, dve_for_board, dve_from_fen
from .graph import get_graph, replay_sans
from .identity import identify_opening
from .keys import parse_pgn_moves


def opening_context(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
    pgn: str | None = None,
    contrast_with_entry_id: str | None = None,
    include_dve: bool = True,
    include_recorded_continuations: bool = True,
    continuation_limit: int = 12,
) -> dict[str, Any]:
    """Deterministic opening context. Zero LLM / Stockfish calls."""
    graph = get_graph()
    if pgn and sans is None:
        sans = parse_pgn_moves(pgn)

    state = identify_opening(fen=fen, sans=sans, graph=graph)
    payload: dict[str, Any] = {
        "schema": "opening_context_v7a",
        "catalog_state": state.to_wire(),
        "graph_metrics_lite": {
            "catalog_entries": graph.metrics["catalog_entries"],
            "unique_position_keys": graph.metrics["unique_position_keys"],
            "pin": graph.metrics.get("pin"),
        },
        "phase_7b_hooks": {
            "family_candidates": sorted(
                {h.family for h in state.exact_identities}
                | ({state.last_historical_match.family} if state.last_historical_match else set())
            ),
            "variation_entry_ids": [h.entry_id for h in state.exact_identities],
            "position_key": state.position_key,
            "structure_binding": "use catalog_state + dve.fingerprint.structure",
            "applicable_concept_ids": [],
            "conceptual_context": "chess_service.openings.conceptual_context.conceptual_opening_context",
        },
        "llm_calls": 0,
        "stockfish_searches": 0,
    }

    if include_recorded_continuations:
        payload["recorded_continuations"] = graph.recorded_continuation_sans(
            state.position_key, limit=continuation_limit
        )

    if include_dve:
        if sans is not None:
            board, _ = replay_sans(sans)
            payload["dve"] = dve_for_board(board)
        elif fen:
            payload["dve"] = dve_from_fen(fen)
        # If exact named, also attach entry-centric DVE for primary identity
        if state.exact_identities:
            primary = state.exact_identities[0]
            payload["dve_primary_entry"] = dve_along_entry(primary.entry_id, graph=graph)

    if contrast_with_entry_id and state.exact_identities:
        payload["contrast"] = contrast_entries(
            state.exact_identities[0].entry_id,
            contrast_with_entry_id,
            graph=graph,
        )

    payload["fingerprint_cache"] = FINGERPRINT_CACHE.stats()
    payload["serialized_bytes"] = len(json.dumps(payload, default=str))
    return payload


def resolve_entry_ids_by_name(substr: str, limit: int = 10) -> list[dict]:
    return find_entries_by_name_substr(substr, limit=limit)

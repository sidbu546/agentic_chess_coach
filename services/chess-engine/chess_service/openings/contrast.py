"""Cheap deterministic contrastive variation analysis (no Stockfish)."""
from __future__ import annotations

from typing import Any, Sequence

import chess

from .dve import dve_along_entry, peer_snapshot_delta
from .graph import OpeningGraph, get_graph, replay_sans
from .keys import position_key


def _path_keys_for_entry(graph: OpeningGraph, entry_id: str) -> list[str]:
    entry = graph.get_entry(entry_id)
    if not entry:
        return []
    _board, keys = replay_sans(entry.sans)
    return keys


def common_reference_keys(keys_a: Sequence[str], keys_b: Sequence[str]) -> list[str]:
    """All shared position keys in order of first appearance in A∩B along prefixes.

    There may be multiple meaningful shared references; we do not assume a unique LCA.
    """
    set_b = set(keys_b)
    shared = []
    seen = set()
    for k in keys_a:
        if k in set_b and k not in seen:
            shared.append(k)
            seen.add(k)
    return shared


def select_reference(
    keys_a: Sequence[str],
    keys_b: Sequence[str],
    *,
    preferred_key: str | None = None,
) -> dict[str, Any]:
    shared = common_reference_keys(keys_a, keys_b)
    if preferred_key and preferred_key in shared:
        chosen = preferred_key
        basis = "explicitly_requested_reference"
    elif shared:
        chosen = shared[-1]  # deepest shared key along defining paths
        basis = "deepest_shared_defining_path_key"
    else:
        chosen = None
        basis = "no_shared_defining_path_key"
    return {
        "reference_key": chosen,
        "shared_keys": shared,
        "basis": basis,
        "unique_lca_assumed": False,
        "disclosure": (
            "Comparison uses a shared reference along catalog defining paths when available. "
            "Multiple shared ancestors may exist; the deepest shared key is the default pedagogical "
            "reference unless an explicit alternative is requested. Arbitrary catalog siblings are "
            "not automatically meaningful contrasts."
        ),
    }


def contrast_entries(
    entry_id_a: str,
    entry_id_b: str,
    *,
    graph: OpeningGraph | None = None,
    preferred_reference_key: str | None = None,
) -> dict[str, Any]:
    graph = graph or get_graph()
    ea, eb = graph.get_entry(entry_id_a), graph.get_entry(entry_id_b)
    if not ea or not eb:
        missing = [x for x, e in ((entry_id_a, ea), (entry_id_b, eb)) if not e]
        raise KeyError(f"unknown entry_id(s): {missing}")

    keys_a = _path_keys_for_entry(graph, entry_id_a)
    keys_b = _path_keys_for_entry(graph, entry_id_b)
    ref = select_reference(keys_a, keys_b, preferred_key=preferred_reference_key)

    board_a, _ = replay_sans(ea.sans)
    board_b, _ = replay_sans(eb.sans)

    same_position = position_key(board_a) == position_key(board_b)
    move_order_diff = {
        "sans_a": list(ea.sans),
        "sans_b": list(eb.sans),
        "identical_defining_sans": list(ea.sans) == list(eb.sans),
        "same_defining_position": same_position,
    }

    # Relative to reference: DVE parent-style from reference ply to each defining position
    vs_ref = {"a": None, "b": None}
    ref_key = ref["reference_key"]
    if ref_key is not None:
        for label, keys, entry in (("a", keys_a, ea), ("b", keys_b, eb)):
            if ref_key not in keys:
                continue
            idx = keys.index(ref_key)
            # replay to reference
            ref_board = chess.Board()
            # keys[0] is start; after n sans, keys[n]
            for san in entry.sans[:idx]:
                ref_board.push_san(san)
            end_board = chess.Board()
            for san in entry.sans:
                end_board.push_san(san)
            vs_ref[label] = {
                "from_reference_key": ref_key,
                "to_key": position_key(end_board),
                "continuation_sans": list(entry.sans[idx:]),
                "peer_delta_from_reference": peer_snapshot_delta(ref_board, end_board),
            }

    return {
        "entry_a": {"entry_id": ea.entry_id, "eco": ea.eco, "name": ea.name, "family": ea.family},
        "entry_b": {"entry_id": eb.entry_id, "eco": eb.eco, "name": eb.name, "family": eb.family},
        "reference": ref,
        "move_order": move_order_diff,
        "dve_a": dve_along_entry(entry_id_a, graph=graph),
        "dve_b": dve_along_entry(entry_id_b, graph=graph),
        "vs_reference": vs_ref,
        "peer_defining_positions": peer_snapshot_delta(board_a, board_b),
        "transposition_note": (
            "Defining positions are identical; differences are move-order / naming only."
            if same_position
            else None
        ),
        "stockfish_used": False,
        "llm_used": False,
    }


def find_entries_by_name_substr(substr: str, graph: OpeningGraph | None = None, limit: int = 20) -> list[dict]:
    graph = graph or get_graph()
    s = substr.lower()
    hits = []
    for e in graph.entries.values():
        if s in e.name.lower():
            hits.append({"entry_id": e.entry_id, "eco": e.eco, "name": e.name})
            if len(hits) >= limit:
                break
    return hits

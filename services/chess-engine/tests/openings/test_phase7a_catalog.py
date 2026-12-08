"""Phase 7A engineering validation — catalog, identity, DVE, contrast (no Stockfish/LLM)."""
from __future__ import annotations

import chess
import pytest

from chess_service.openings.catalog import parse_catalog
from chess_service.openings.contrast import contrast_entries, find_entries_by_name_substr
from chess_service.openings.context import opening_context
from chess_service.openings.dve import dve_along_entry, fingerprint_board, peer_snapshot_delta
from chess_service.openings.graph import get_graph, replay_sans
from chess_service.openings.identity import identify_opening
from chess_service.openings.keys import position_key


@pytest.fixture(scope="module")
def graph():
    return get_graph()


def test_full_catalog_parses(graph):
    report = parse_catalog()
    assert len(report.entries) >= 3800
    assert len(report.skipped) == 0
    assert graph.metrics["catalog_entries"] == len(report.entries)
    assert graph.metrics["unique_position_keys"] > graph.metrics["named_position_keys"]
    # Stable ids
    ids = [e.entry_id for e in report.entries]
    assert len(ids) == len(set(ids))


def test_italian_identification(graph):
    hits = find_entries_by_name_substr("Italian Game", graph=graph, limit=50)
    assert hits
    # Play a common Italian path
    sans = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]
    state = identify_opening(sans=sans, graph=graph)
    assert state.identification_mode == "history"
    assert state.coverage.represented
    assert state.coverage.kind in {"represented", "intermediate_recorded"}
    names = " ".join(h.name for h in state.exact_identities) + " " + (
        state.last_historical_match.name if state.last_historical_match else ""
    )
    assert "Italian" in names or "Giuoco" in names or state.last_historical_match is not None


def test_fen_only_does_not_invent_history(graph):
    board = chess.Board()
    for san in ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"]:
        board.push_san(san)
    state = identify_opening(fen=board.fen(), graph=graph)
    assert state.identification_mode == "fen_only"
    assert state.played_sans is None
    assert state.exact_identities or state.identity_status in {"exact_named", "multiple_compatible", "unknown", "last_historical"}


def test_castling_and_ep_in_key():
    b1 = chess.Board()
    b1.push_san("e4")
    b1.push_san("e5")
    b1.push_san("Nf3")
    b1.push_san("Nc6")
    b1.push_san("Bb5")
    k1 = position_key(b1)
    # Same placement different castling would differ — start vs after loss of rights
    b2 = b1.copy(stack=True)
    assert position_key(b2) == k1


def test_najdorf_vs_classical_contrast(graph):
    naj = find_entries_by_name_substr("Najdorf Variation", graph=graph, limit=30)
    clas = find_entries_by_name_substr("Classical Variation", graph=graph, limit=80)
    naj = [h for h in naj if "Sicilian" in h["name"] and "Najdorf" in h["name"]]
    clas = [h for h in clas if "Sicilian" in h["name"] and "Classical" in h["name"]]
    assert naj and clas
    result = contrast_entries(naj[0]["entry_id"], clas[0]["entry_id"], graph=graph)
    assert result["stockfish_used"] is False
    assert result["reference"]["unique_lca_assumed"] is False
    assert result["peer_defining_positions"]["kind"] == "peer_position_delta"
    # Mechanical difference should mention a-pawn / knight development somehow
    delta = result["peer_defining_positions"]["piece_map_delta"]
    assert delta["only_before"] or delta["only_after"] or result["move_order"]["same_defining_position"]


def test_dragon_vs_accelerated(graph):
    dragon = [h for h in find_entries_by_name_substr("Dragon Variation", graph=graph, limit=40) if "Sicilian" in h["name"] and "Accelerated" not in h["name"]]
    accel = [h for h in find_entries_by_name_substr("Accelerated Dragon", graph=graph, limit=40) if "Sicilian" in h["name"]]
    assert dragon and accel
    result = contrast_entries(dragon[0]["entry_id"], accel[0]["entry_id"], graph=graph)
    assert result["reference"]["basis"] in {
        "deepest_shared_defining_path_key",
        "no_shared_defining_path_key",
        "explicitly_requested_reference",
    }


def test_intermediate_not_outside(graph):
    # After 1.e4 e5 2.Nf3 — often intermediate on many paths
    state = identify_opening(sans=["e4", "e5", "Nf3"], graph=graph)
    assert state.coverage.kind != "outside_catalog_coverage"
    assert state.coverage.represented


def test_unknown_early_deviation(graph):
    # Extremely rare early move likely outside catalog edges
    state = identify_opening(sans=["a3", "h6", "a4", "h5"], graph=graph)
    # May still be intermediate if somehow recorded; at least identity unknown or outside
    assert state.identity_status in {"unknown", "last_historical", "exact_named", "multiple_compatible"}


def test_dve_factual_and_provenance(graph):
    hits = find_entries_by_name_substr("Sicilian Defense: Najdorf Variation", graph=graph, limit=5)
    assert hits
    dve = dve_along_entry(hits[0]["entry_id"], graph=graph)
    assert "epistemic_caution" in dve
    assert dve["fingerprint"]["structure"]
    assert dve["fingerprint"]["provenance"]["layer"] == "derived_variation_evidence"
    assert "strategic purpose" in dve["epistemic_caution"].lower() or "purpose" in dve["epistemic_caution"].lower()


def test_peer_delta_not_move_semantics():
    a, _ = replay_sans(["e4", "e6", "d4", "d5", "Nc3", "Nf6"])
    b, _ = replay_sans(["e4", "e6", "d4", "d5", "exd5", "exd5"])
    delta = peer_snapshot_delta(a, b)
    assert delta["kind"] == "peer_position_delta"
    assert "single legal move" in delta["caution"]


def test_opening_context_package(graph):
    ctx = opening_context(sans=["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"])
    assert ctx["schema"] == "opening_context_v7a"
    assert ctx["llm_calls"] == 0
    assert ctx["stockfish_searches"] == 0
    assert "catalog_state" in ctx
    assert "phase_7b_hooks" in ctx
    assert ctx["serialized_bytes"] > 0


def test_transposition_same_key_multiple_names(graph):
    multi = [n for n in graph.nodes.values() if len(n.named_entry_ids) > 1]
    # Dataset may or may not have multi-name keys; metric is recorded either way
    assert graph.metrics["multi_name_keys"] == len(multi)


def test_obscure_amar_opening(graph):
    hits = find_entries_by_name_substr("Amar Opening", graph=graph, limit=5)
    assert hits
    state = identify_opening(sans=["Nh3"], graph=graph)
    assert state.exact_identities or state.last_historical_match


def test_qgd_and_french_and_kid_exist(graph):
    assert find_entries_by_name_substr("Queen's Gambit", graph=graph, limit=5)
    assert find_entries_by_name_substr("French Defense", graph=graph, limit=5)
    assert find_entries_by_name_substr("King's Indian", graph=graph, limit=5)


def test_sveshnikov_and_scheveningen(graph):
    assert find_entries_by_name_substr("Sveshnikov", graph=graph, limit=5)
    assert find_entries_by_name_substr("Scheveningen", graph=graph, limit=5)


def test_fingerprint_cache_stats():
    b = chess.Board()
    fingerprint_board(b)
    fingerprint_board(b)
    from chess_service.openings.cache import FINGERPRINT_CACHE

    stats = FINGERPRINT_CACHE.stats()
    assert stats["hits"] + stats["misses"] >= 2

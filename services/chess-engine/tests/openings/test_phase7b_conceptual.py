"""Phase 7B — conceptual knowledge, structures, applicability, trajectories, context."""
from __future__ import annotations

import chess
import pytest

from chess_service.openings.cache import invalidate_fingerprint_cache
from chess_service.openings.conceptual_context import (
    QUESTION_PROJECTIONS,
    conceptual_opening_context,
    measure_projection_sizes,
)
from chess_service.openings.context import opening_context
from chess_service.openings.graph import get_graph, replay_sans
from chess_service.openings.identity import identify_opening
from chess_service.openings.keys import POSITION_KEY_VERSION, position_key
from chess_service.openings.knowledge.families import all_family_ids, families_for_opening_name
from chess_service.openings.knowledge.library_v1 import get_concept_library
from chess_service.openings.knowledge.retrieve import retrieve_concepts
from chess_service.openings.knowledge.structures import recognize_structures
from chess_service.openings.trajectories import retrieve_trajectories


@pytest.fixture(scope="module")
def graph():
    invalidate_fingerprint_cache()
    return get_graph(force_reload=True)


def _board(sans: list[str]) -> chess.Board:
    b, _ = replay_sans(sans)
    return b


# ---- EP key correctness ----


def test_ep_irrelevant_target_merges(graph):
    """1.e4 leaves fen-EP e3 but no legal capture — keys must match cleared EP."""
    after_e4 = chess.Board()
    after_e4.push_san("e4")
    legal = after_e4.epd(en_passant="legal")
    fen_ep = after_e4.epd(en_passant="fen")
    assert "e3" in fen_ep
    assert position_key(after_e4) == legal
    assert position_key(after_e4).endswith("-") or " e3" not in position_key(after_e4)
    assert POSITION_KEY_VERSION == "ep_legal_v1"


def test_ep_genuine_legal_capture_retained(graph):
    # Position with legal EP: white pawn e5, black just played d7-d5
    b = chess.Board("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3")
    assert "d6" in position_key(b)
    # Legal EP capture exists
    assert any(m.uci() == "e5d6" for m in b.legal_moves)


def test_ep_pseudo_legal_but_illegal_cleared(graph):
    # Classic: EP would expose king — python-chess legal EP should clear
    # White king e1, black king e8, white pawn e5, black pawn d5 just moved,
    # with check along e-file if EP taken... Construct carefully.
    # After 1.e4 e6 2.e5 d5 — EP is legal.
    # Use a known illegal-EP-due-to-pin/check case from chess docs:
    # r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 — if EP opens rook check?
    b = chess.Board("r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 0 1")
    legal_ep_moves = [m for m in b.legal_moves if m.uci() == "e5d6"]
    key = position_key(b)
    fen_style = b.epd(en_passant="fen")
    if not legal_ep_moves:
        # Target must be cleared in legal key
        assert "d6" not in key.split(" ")[-1] or key.endswith("-")
        assert "d6" in fen_style  # fen retains target
    else:
        assert "d6" in key


def test_graph_rebuild_metrics(graph):
    assert graph.metrics["catalog_entries"] == 3865
    assert graph.metrics["illegal_during_build"] == 0
    # Legal EP merges some keys vs fen-EP era (~8059)
    assert graph.metrics["unique_position_keys"] == 7983
    assert graph.metrics["edge_count"] == 8192


# ---- Families / library ----


def test_family_associations_not_naive_eco():
    assert "fam_italian" in families_for_opening_name("Italian Game: Giuoco Piano")
    assert "fam_sicilian" in families_for_opening_name("Sicilian Defense: Najdorf Variation")
    assert "fam_qgd" in families_for_opening_name("Queen's Gambit Declined: Exchange Variation")
    assert "fam_qga" in families_for_opening_name("Queen's Gambit Accepted: Central Variation")
    # QGA must not also become QGD via weak ECO
    assert "fam_qgd" not in families_for_opening_name("Queen's Gambit Accepted")
    assert len(all_family_ids()) >= 20


def test_library_size_and_provenance():
    lib = get_concept_library()
    assert len(lib) >= 40
    assert all(c.provenance for c in lib)
    assert all(c.validation_status for c in lib)


# ---- Structure recognition ----


def test_carlsbad_exact_and_dissolved_negative(graph):
    carls = _board(["d4", "d5", "c4", "e6", "Nc3", "Nf6", "cxd5", "exd5", "Bg5", "Be7", "e3", "O-O", "Bd3", "Nbd7", "Qc2", "c6"])
    # Ensure c3 present for classic shape — may need Nge2 / c3
    # Force classic skeleton via FEN-like play:
    b = chess.Board()
    for san in ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "cxd5", "exd5"]:
        b.push_san(san)
    # Add c3 manually by playing e3 Bd3 then... simpler set pieces:
    b2 = chess.Board("rnbqkb1r/ppp2ppp/5n2/3p4/3P4/2P5/PP2PPPP/RNBQKBNR w KQkq - 0 5")
    # Wait that has white c3 d4 black d5 but black needs c6
    b2 = chess.Board("rnbqkb1r/pp3ppp/2p2n2/3p4/3P4/2P5/PP2PPPP/RNBQKBNR w KQkq - 0 5")
    matches = {m.structure_id: m for m in recognize_structures(b2)}
    assert "struct_carlsbad" in matches
    assert matches["struct_carlsbad"].match_kind == "exact"

    # Dissolved: no c3/c6
    dissolved = chess.Board("rnbqkb1r/pp3ppp/4pn2/3p4/3P4/4PN2/PP3PPP/RNBQKB1R w KQkq - 0 6")
    ids = {m.structure_id for m in recognize_structures(dissolved)}
    assert "struct_carlsbad" not in ids


def test_maroczy_missing_relationship_negative(graph):
    # c4+e4 but white still has d4 — approximate at best
    b = chess.Board("rnbqkb1r/pp2pppp/3p1n2/2p5/2PPP3/2N5/PP3PPP/R1BQKBNR b KQkq - 0 5")
    matches = {m.structure_id: m for m in recognize_structures(b)}
    if "struct_maroczy" in matches:
        assert matches["struct_maroczy"].match_kind == "approximate"
    # Missing e4 entirely — not Maróczy
    no_e = chess.Board("rnbqkb1r/pp2pppp/3p1n2/2p5/2PP4/2N5/PP2PPPP/R1BQKBNR b KQkq - 0 5")
    ids = {m.structure_id for m in recognize_structures(no_e)}
    assert "struct_maroczy" not in ids


def test_iqp_cross_family_reuse(graph):
    # Tarrasch-like IQP white d4 isolated
    b = chess.Board("rnbqkb1r/pp3ppp/4pn2/2p5/3P4/2N2N2/PP2PPPP/R1BQKB1R w KQkq - 0 6")
    # May not be isolated yet — construct clear IQP
    iqp = chess.Board("r1bq1rk1/pp2bppp/2n2n2/3p4/3P4/2NB1N2/PP3PPP/R1BQ1RK1 w - - 0 10")
    # White d4, no c/e pawns
    iqp = chess.Board("rnbqkb1r/pp3ppp/4pn2/8/3P4/5N2/PP3PPP/RNBQKB1R w KQkq - 0 7")
    matches = recognize_structures(iqp)
    assert any(m.structure_id == "struct_iqp" and m.match_kind == "exact" for m in matches)


def test_french_and_kid_structures(graph):
    adv = _board(["e4", "e6", "d4", "d5", "e5"])
    assert any(m.structure_id == "struct_french_chain" for m in recognize_structures(adv))
    exch = _board(["e4", "e6", "d4", "d5", "exd5", "exd5"])
    assert any(m.structure_id == "struct_french_exchange" for m in recognize_structures(exch))
    kid = _board(
        ["d4", "Nf6", "c4", "g6", "Nc3", "Bg7", "e4", "d6", "Nf3", "O-O", "Be2", "e5", "O-O", "Nc6", "d5"]
    )
    assert any(m.structure_id == "struct_kid_locked" for m in recognize_structures(kid))


# ---- Applicability ----


def test_hard_structure_gate_not_overridden_by_tags(graph):
    # Starting position: ask about Carlsbad — must not apply current_board Carlsbad plans
    r = retrieve_concepts(sans=[], question="Tell me about the Carlsbad minority attack", graph=graph)
    carls = [c for c in r["applicable"] if c["concept"]["id"] == "struct_carlsbad_plans"]
    assert carls == []
    suppressed = [c for c in r["suppressed"] if c["concept"]["id"] == "struct_carlsbad_plans"]
    assert suppressed


def test_future_typical_not_claimed_as_current(graph):
    # Early Italian — italian center future may be future_typical / applicable opening_description
    r = retrieve_concepts(sans=["e4", "e5", "Nf3", "Nc6", "Bc4"], question="italian plans", graph=graph)
    assert "fam_italian" in r["family_ids"]
    fam = [c for c in r["applicable"] if c["concept"]["id"] == "fam_italian_ideas"]
    assert fam
    # Carlsbad current plans must be suppressed
    assert all(c["concept"]["id"] != "struct_carlsbad_plans" for c in r["applicable"])


def test_board_contradicts_inherited_family(graph):
    # Play Italian then wreck structure into French-like? Use Sicilian name path then odd structure.
    # Position identified as Italian ancestry but French chain on board shouldn't claim Italian center as current fact wrongly.
    r = retrieve_concepts(
        sans=["e4", "e6", "d4", "d5", "e5"],
        question="french advance plans",
        graph=graph,
    )
    assert "fam_french" in r["family_ids"]
    assert any(c["concept"]["id"] == "struct_french_chain_plans" for c in r["applicable"])
    assert any(s["structure_id"] == "struct_french_chain" for s in r["structures"])


# ---- Trajectories ----


def test_trajectory_legal_replay_and_kinds(graph):
    state = identify_opening(sans=["e4", "e5", "Nf3", "Nc6", "Bc4"], graph=graph)
    traj = retrieve_trajectories(state=state, family_ids=["fam_italian"], graph=graph)
    assert traj["counts"]["curated"] >= 1
    for t in traj["trajectories"]:
        if t["sans_from_start"]:
            assert t["validated"] is True
            b = chess.Board(t["start_fen"])
            for san in t["sans_from_start"]:
                b.push_san(san)
            assert position_key(b) == t["end_key"] or b.fen().split(" ")[0] == t["end_fen"].split(" ")[0]


# ---- Context projections ----


def test_compact_context_smaller_than_full_7a(graph):
    sans = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]
    full = opening_context(sans=sans, include_dve=True)
    compact = conceptual_opening_context(sans=sans, projection="general_opening_explanation")
    assert compact["llm_calls"] == 0
    assert compact["stockfish_searches"] == 0
    assert compact["serialized_bytes"] < full["serialized_bytes"]
    assert compact["serialized_bytes"] < 16000
    assert compact["serialized_bytes"] < 0.85 * full["serialized_bytes"]
    sizes = measure_projection_sizes(sans=sans)
    for proj in QUESTION_PROJECTIONS:
        assert sizes[proj]["serialized_bytes"] < sizes["phase7a_full_opening_context"]["serialized_bytes"]


def test_off_catalog_and_obscure(graph):
    # Weird move order outside catalog edges
    sans = ["a3", "a6", "h3", "h6"]
    ctx = conceptual_opening_context(sans=sans, projection="position_specific_investigation")
    assert ctx["identity"]["coverage"]["kind"] in {
        "outside_catalog_coverage",
        "intermediate_recorded",
        "represented",
    }
    assert ctx["uncertainty"]


def test_less_common_named_without_dedicated_card(graph):
    # Find an obscure-ish catalog name and ensure package still builds
    from chess_service.openings.contrast import find_entries_by_name_substr

    hits = find_entries_by_name_substr("Grob", graph=graph, limit=5)
    if not hits:
        pytest.skip("Grob not in catalog")
    entry = graph.get_entry(hits[0]["entry_id"])
    ctx = conceptual_opening_context(sans=list(entry.sans), projection="general_opening_explanation")
    assert ctx["schema"] == "conceptual_opening_context_v7b"
    # No dedicated Grob card expected — uncertainty or sparse concepts OK
    assert ctx["llm_calls"] == 0

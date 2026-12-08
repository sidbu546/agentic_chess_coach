"""Phase 8B: recognition, techniques, progress, retrieval, context, negative controls."""
from __future__ import annotations

import chess
import pytest

from chess_service.endgames.budget import ProbeBudget
from chess_service.endgames.conceptual_context import build_endgame_context
from chess_service.endgames.context_service import build_endgame_context_response
from chess_service.endgames.knowledge.library_v1 import library_stats, TECHNIQUES
from chess_service.endgames.knowledge.maneuvers import assess_candidates, generate_candidates
from chess_service.endgames.knowledge.positions import POSITIONS, validate_all_legal
from chess_service.endgames.knowledge.progress import assess_technique_progress
from chess_service.endgames.knowledge.retrieve import retrieve_techniques
from chess_service.endgames.knowledge.trajectories import validate_all_trajectories
from chess_service.endgames.recognition import recognize_endgame
from chess_service.endgames.recognition.geometry import opposition_geometry, square_is_light
from chess_service.endgames.recognition.signatures import material_signature


def test_positions_and_trajectories_legal():
    assert validate_all_legal() == []
    assert validate_all_trajectories() == []


def test_library_coverage_tiers():
    stats = library_stats()
    assert stats["technique_count"] >= 20
    assert stats["tier1"] >= 10
    assert stats["with_deterministic_progress"] >= 8


def test_material_signatures_and_orientation():
    w = chess.Board("4k3/8/8/8/8/4K3/8/7Q w - - 0 1")
    b = chess.Board("7q/8/4k3/8/8/8/8/4K3 b - - 0 1")
    sw, sb = material_signature(w), material_signature(b)
    assert sw.relative_key == "KQvK"
    assert sb.relative_key == "KQvK"
    assert sw.attacker_color == "white"
    assert sb.attacker_color == "black"


def test_color_reversed_kq_recognition():
    b = chess.Board("7q/8/4k3/8/8/8/8/4K3 b - - 0 1")
    bundle = recognize_endgame(b)
    ids = {p.pattern_id for p in bundle.patterns if p.tier == "verified_pattern"}
    assert "kq_mate" in ids


def test_opposition_geometry_not_outcome():
    b = chess.Board("8/8/8/3k4/8/3K4/3P4/8 w - - 0 1")
    og = opposition_geometry(b)
    assert og.direct_opposition
    # recognition must not claim win
    prog = assess_technique_progress(b, "opposition")
    assert all(m.status != "achieved" or "outcome" not in m.notes.lower() for m in prog.milestones)


def test_lucena_hard_gate_negative_control():
    like = chess.Board("8/8/8/4k3/8/4P3/4K3/2R4r w - - 0 1")
    bundle = recognize_endgame(like)
    luc = next(p for p in bundle.patterns if p.pattern_id == "lucena")
    assert luc.tier != "verified_pattern"
    assert luc.tier != "exact_canonical"
    ret = retrieve_techniques(like, question_text="is this Lucena?", projection="named_theoretical")
    # Must not unconditionally classify as current_board Lucena
    for r in ret.requested_reference + ret.displayed_board:
        if r.technique.id == "lucena":
            assert r.kind != "current_board_applicable" or r.failed_hard_predicates


def test_lucena_canonical_verified():
    b = chess.Board("1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1")
    luc = next(p for p in recognize_endgame(b).patterns if p.pattern_id == "lucena")
    assert luc.tier == "verified_pattern"
    prog = assess_technique_progress(b, "lucena")
    assert prog.applicable
    assert any(m.subgoal_id == "confirm_applicable" and m.status == "achieved" for m in prog.milestones)


def test_philidor_hold_and_fail():
    hold = chess.Board("4k3/8/r7/4P3/8/8/8/4K2R b - - 0 1")
    fail = chess.Board("8/8/4k3/4P3/8/8/8/R3K2r w - - 0 1")
    ph = next(p for p in recognize_endgame(hold).patterns if p.pattern_id == "philidor")
    pf = next(p for p in recognize_endgame(fail).patterns if p.pattern_id == "philidor")
    assert ph.tier == "verified_pattern"
    assert pf.tier != "verified_pattern"


def test_wrong_bishop_corner_vs_cutoff():
    hold = chess.Board("7k/8/8/8/8/8/7P/5B1K w - - 0 1")
    cut = chess.Board("8/8/8/8/8/k7/7P/5B1K w - - 0 1")
    assert square_is_light(chess.F1) != square_is_light(chess.H8)
    wh = assess_technique_progress(hold, "wrong_bishop_rook_pawn")
    wc = assess_technique_progress(cut, "wrong_bishop_rook_pawn")
    corner_h = next(m for m in wh.milestones if m.subgoal_id == "corner_access")
    corner_c = next(m for m in wc.milestones if m.subgoal_id == "corner_access")
    assert corner_h.status == "achieved"
    assert corner_c.status == "pending"


def test_question_tags_do_not_override_hard_predicates():
    start = chess.Board()
    ret = retrieve_techniques(start, question_text="Is this a Lucena position?", projection="named_theoretical")
    for r in ret.displayed_board:
        assert not (r.technique.id == "lucena" and r.kind == "current_board_applicable")
    # Teaching request still gets general explanation
    teach = retrieve_techniques(start, question_text="Teach me Lucena", projection="general_technique")
    assert any(r.technique.id == "lucena" and r.kind == "general_explanation" for r in teach.general + teach.requested_reference)


def test_non_endgame_not_misapplied():
    ctx = build_endgame_context(
        position={"start_fen": chess.STARTING_FEN, "moves": []},
        projection="position_technique",
        compact=True,
    )
    pats = ctx.get("patterns") or []
    assert not any(p.get("pattern_id") in ("lucena", "philidor") and p.get("tier") == "verified_pattern" for p in pats)


def test_krk_progress_partial():
    # Defender not yet on the a/h edge (central file) vs already confined to a-file.
    open_ = chess.Board("8/8/4k3/8/8/4K3/8/R7 w - - 0 1")
    partial = chess.Board("8/8/8/8/8/1K5R/8/1k6 w - - 0 1")
    po = assess_technique_progress(open_, "kr_mate")
    pp = assess_technique_progress(partial, "kr_mate")
    edge_o = next(m for m in po.milestones if m.subgoal_id == "reduce_space")
    edge_p = next(m for m in pp.milestones if m.subgoal_id == "reduce_space")
    assert edge_o.status == "pending"
    assert edge_p.status == "achieved"


def test_candidates_legal_and_scope_disclosed():
    b = chess.Board("4k3/8/8/8/8/4K3/8/R7 w - - 0 1")
    cands = generate_candidates(b, "kr_mate", limit=8)
    assert cands
    for c in cands:
        assert chess.Move.from_uci(c.uci) in b.legal_moves
    out = assess_candidates(b, "kr_mate", include_tablebase=False, limit=5)
    assert "not exhaustive" in out["scope"].lower() or "Bounded" in out["scope"]


def test_shared_probe_budget_not_reset():
    b = chess.Board("4k3/8/8/8/8/4K3/8/7Q w - - 0 1")
    budget = ProbeBudget(max_probes=3)

    def probe_fn(board, bud):
        assert bud is budget
        if not bud.allow():
            return {"wdl": None, "available": False}
        bud.record(1, "test")
        return {"wdl": 2, "available": True}

    out = assess_candidates(b, "kq_mate", budget=budget, include_tablebase=True, probe_fn=probe_fn, limit=4)
    assert out["shared_probe_budget"]["used"] >= 1
    assert out["shared_probe_budget"]["max_probes"] == 3
    # Budget should be exhausted or partially used without reset
    assert budget.used <= budget.max_probes or "exhausted" in " ".join(budget.notes)


def test_context_zero_llm_stockfish():
    resp = build_endgame_context_response(
        {
            "position": {"start_fen": "4k3/8/8/8/8/4K3/8/7Q w - - 0 1", "moves": []},
            "projection": "general_technique",
            "question": "Explain king and queen mate",
            "technique_ids": ["kq_mate"],
        }
    )
    assert resp["schema_version"] == "0.7.0"
    assert resp["meta"]["llm_calls"] == 0
    assert resp["meta"]["stockfish_searches"] == 0
    assert resp["meta"]["serialized_prompt_bytes"] < resp["meta"]["serialized_package_bytes"]


def test_tablebase_optional_graceful():
    ctx = build_endgame_context(
        position={"start_fen": "4k3/8/8/8/8/4K3/8/7Q w - - 0 1", "moves": []},
        projection="position_technique",
        include_tablebase=False,
        compact=False,
    )
    assert ctx["tablebase"] is None
    assert ctx["recognition"]["signature"]["relative_key"] == "KQvK"


def test_bishop_color_helper():
    assert square_is_light(chess.A1) is False
    assert square_is_light(chess.H1) is True


@pytest.mark.parametrize("pos", POSITIONS, ids=[p.id for p in POSITIONS])
def test_each_curated_position_recognizes(pos):
    board = pos.board()
    assert board.is_valid()
    bundle = recognize_endgame(board)
    assert bundle.signature.piece_count == len(board.piece_map())

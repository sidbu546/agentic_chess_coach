"""Phase 8D tablebase vs engine evidence precedence."""
from __future__ import annotations

from coach.evidence_precedence import reconcile_review_move_evidence, teaching_precedence_summary


def test_tb_draw_precedes_engine_win_narration():
    payload = {
        "verdict": "best",
        "explanation_license": "CONCRETE",
        "tablebase_evidence": {
            "available": True,
            "probe_status": "ok",
            "root_wdl": 0,
            "outcome_transition": "outcome_preserved",
            "relation_to_root": "preserves",
            "clock": {"halfmove_clock": 12},
        },
    }
    out = reconcile_review_move_evidence(payload)
    channels = out["evidence_channels"]["channels"]
    assert channels["theoretical_outcome"]["established"] is True
    assert channels["theoretical_outcome"]["wdl"] == 0
    guidance = out["evidence_channels"]["precedence"]["guidance"]
    assert any("theoretical draw" in g.lower() or "wdl=0" in g.lower() for g in guidance)
    # Engine channel preserved separately
    assert channels["engine_move_quality"]["verdict"] == "best"
    summary = teaching_precedence_summary(out["evidence_channels"])
    assert "Evidence precedence" in summary


def test_worsening_move_not_described_as_preserving():
    payload = {
        "verdict": "best",
        "tablebase_evidence": {
            "available": True,
            "probe_status": "ok",
            "root_wdl": 2,
            "outcome_transition": "outcome_worsened",
            "relation_to_root": "worsens",
        },
    }
    out = reconcile_review_move_evidence(payload)
    guidance = out["evidence_channels"]["precedence"]["guidance"]
    assert any("worsens" in g.lower() for g in guidance)


def test_same_wdl_preserving_with_harsh_engine_flags_conflict():
    payload = {
        "verdict": "mistake",
        "tablebase_evidence": {
            "available": True,
            "probe_status": "ok",
            "root_wdl": 2,
            "outcome_transition": "outcome_preserved",
            "relation_to_root": "preserves",
        },
    }
    out = reconcile_review_move_evidence(payload)
    conflicts = out["evidence_channels"]["precedence"]["conflicts"]
    assert conflicts
    guidance = out["evidence_channels"]["precedence"]["guidance"]
    assert any("same-wdl" in g.lower() or "teaching" in g.lower() for g in guidance)


def test_no_tb_preserves_engine_only_behavior():
    payload = {"verdict": "inaccuracy", "explanation_license": "GRADUAL"}
    out = reconcile_review_move_evidence(payload)
    assert out["evidence_channels"]["channels"]["theoretical_outcome"]["established"] is False
    assert "fabricate" in out["evidence_channels"]["precedence"]["when_tb_unavailable"].lower()

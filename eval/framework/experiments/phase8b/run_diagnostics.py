#!/usr/bin/env python3
"""Phase 8B deterministic evidence-package diagnostics (~20 cases). Zero LLM."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "chess-engine"))

import chess  # noqa: E402

from chess_service.endgames.conceptual_context import build_endgame_context  # noqa: E402
from chess_service.endgames.knowledge.library_v1 import library_stats  # noqa: E402
from chess_service.endgames.knowledge.positions import POSITIONS, get_position  # noqa: E402
from chess_service.endgames.knowledge.progress import assess_technique_progress  # noqa: E402
from chess_service.endgames.recognition import recognize_endgame  # noqa: E402

CASES = [
    ("1_kqk", "pos_kqk_basic", "kq_mate", "position_technique", "King and queen mate"),
    ("2_krk_open", "pos_krk_open", "kr_mate", "position_technique", "KRK not confined"),
    ("3_krk_partial", "pos_krk_partial", "kr_mate", "position_technique", "KRK partial progress"),
    ("4_kbb", "pos_kbb_basic", "kbb_mate", "position_technique", "Two bishops"),
    ("5_opposition", "pos_opp_direct", "opposition", "position_technique", "Opposition"),
    ("6_opp_insufficient", "pos_opp_insufficient", "opposition", "position_technique", "Opposition insufficient"),
    ("7_key_squares", "pos_key_access", "key_squares", "position_technique", "Key squares"),
    ("8_pawn_race", "pos_pawn_race", "pawn_races", "position_technique", "Pawn race"),
    ("9_breakthrough", "pos_breakthrough", "pawn_races", "general_technique", "Breakthrough"),
    ("10_lucena", "pos_lucena_canonical", "lucena", "position_technique", "Canonical Lucena"),
    ("11_lucena_fail", "pos_lucena_like_fail", "lucena", "named_theoretical", "Is this Lucena?"),
    ("12_philidor", "pos_philidor_hold", "philidor", "position_technique", "Philidor"),
    ("13_philidor_fail", "pos_philidor_fail", "philidor", "position_technique", "Philidor fail"),
    ("14_wrong_bishop_hold", "pos_wrong_bishop_hold", "wrong_bishop_rook_pawn", "position_technique", "Wrong bishop hold"),
    ("15_wrong_bishop_cut", "pos_wrong_bishop_cutoff", "wrong_bishop_rook_pawn", "position_technique", "Wrong bishop cutoff"),
    ("16_candidates", "pos_kqk_basic", "kq_mate", "candidate_comparison", "Candidate comparison"),
    ("17_complex", "pos_complex_outside_tb", "multi_piece_conversion", "position_technique", "Complex ending"),
    ("18_teach_unrelated", "pos_non_endgame", "lucena", "general_technique", "Teach me Lucena"),
    ("19_non_endgame", "pos_non_endgame", None, "position_technique", "Starting position"),
    ("20_color_reversed", "pos_kqk_color_reversed", "kq_mate", "position_technique", "Color reversed KQK"),
]


def main() -> int:
    t0 = time.perf_counter()
    results = []
    for cid, pid, tech, proj, q in CASES:
        pos = get_position(pid)
        assert pos is not None, pid
        board = pos.board()
        t1 = time.perf_counter()
        recog = recognize_endgame(board)
        recog_ms = (time.perf_counter() - t1) * 1000
        t2 = time.perf_counter()
        progress = assess_technique_progress(board, tech).to_wire() if tech else None
        prog_ms = (time.perf_counter() - t2) * 1000
        t3 = time.perf_counter()
        ctx = build_endgame_context(
            position={"start_fen": pos.fen, "moves": []},
            projection=proj,
            question_text=q,
            requested_technique_ids=[tech] if tech else None,
            include_candidates=(proj == "candidate_comparison"),
            include_tablebase=False,
            compact=True,
        )
        ctx_ms = (time.perf_counter() - t3) * 1000
        results.append(
            {
                "id": cid,
                "position_id": pid,
                "fen": pos.fen,
                "question": q,
                "projection": proj,
                "signature": recog.signature.to_wire(),
                "patterns": [
                    {"id": p.pattern_id, "tier": p.tier, "failed": p.failed_preconditions}
                    for p in recog.patterns
                    if p.tier != "no_match"
                ],
                "progress": progress,
                "context_keys": sorted(ctx.keys()),
                "timings_ms": {
                    "recognition": round(recog_ms, 3),
                    "progress": round(prog_ms, 3),
                    "context": round(ctx_ms, 3),
                },
                "serialized_context_bytes": len(json.dumps(ctx, default=str)),
                "outcome_claim": pos.outcome_claim,
                "outcome_basis": pos.outcome_basis,
                "limitations": recog.limitations,
            }
        )

    out = {
        "schema": "phase8b_diagnostics_v1",
        "library": library_stats(),
        "position_count": len(POSITIONS),
        "case_count": len(results),
        "total_ms": round((time.perf_counter() - t0) * 1000, 3),
        "cases": results,
    }
    out_path = ROOT / "eval" / "framework" / "experiments" / "phase8b" / "diagnostics_output.json"
    out_path.write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps({"wrote": str(out_path), "cases": len(results), "library": library_stats(), "total_ms": out["total_ms"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

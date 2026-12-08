#!/usr/bin/env python3
"""Phase 8D focused diagnostics — freeze cases, measure deterministic investigation.

Run from services/chess-engine with Stockfish available:
  PYTHONPATH=. python scripts/phase8d_diagnostics.py

Does not call OpenRouter. Marks synthesis as unvalidated.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import chess

from chess_service.config import resolve_stockfish_path
from chess_service.engine.pool import EnginePool
from chess_service.endgames.knowledge.progress import assess_technique_progress
from chess_service.skills.endgame_investigation import analyze_endgame

# Frozen independently validated legal positions (not FINAL_TEST material).
CASES = [
    {"id": 1, "name": "rook_conversion_outside_tb", "fen": "8/5k2/8/8/8/4R3/5PK1/8 w - - 0 1", "objective": "assess_conversion", "include_tb": False},
    {"id": 2, "name": "king_vs_pawn_advance", "fen": "8/8/1k6/8/8/1K6/1P6/8 w - - 0 1", "objective": "compare_conversion_plans", "include_tb": False},
    {"id": 3, "name": "active_rook_vs_passive", "fen": "8/8/8/1k6/8/1K6/1P6/1R6 w - - 0 1", "objective": "compare_conversion_plans", "include_tb": False},
    {"id": 4, "name": "competing_passers", "fen": "8/8/1k6/3p4/8/1K3P2/1P6/8 w - - 0 1", "objective": "assess_conversion", "include_tb": False},
    {"id": 5, "name": "pawn_race_geometry", "fen": "8/4P3/8/8/8/8/4p3/4K1k1 w - - 0 1", "objective": "explain_endgame_decision", "include_tb": True},
    {"id": 6, "name": "lucena_bridge", "fen": "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1", "objective": "resolve_technique_milestone", "technique_id": "lucena", "include_tb": True},
    {"id": 7, "name": "philidor_checks", "fen": "4k3/8/r7/4P3/8/8/8/R3K3 b - - 0 1", "objective": "resolve_technique_milestone", "technique_id": "philidor", "include_tb": True},
    {"id": 8, "name": "wrong_bishop", "fen": "8/8/8/8/8/7k/7P/6BK w - - 0 1", "objective": "resolve_technique_milestone", "technique_id": "wrong_bishop_rook_pawn", "include_tb": True},
    {"id": 9, "name": "defensive_resources", "fen": "8/8/8/8/4k3/8/4P3/4K2R b - - 0 1", "objective": "investigate_defensive_resources", "include_tb": True},
    {"id": 10, "name": "checking_resource", "fen": "8/8/8/4k3/8/8/4P3/R3K3 b - - 0 1", "objective": "investigate_drawing_mechanism", "include_tb": True},
    {"id": 11, "name": "suspected_fortress", "fen": "8/8/5k2/5p2/5P2/5K2/8/4B3 w - - 0 1", "objective": "investigate_fortress_hypothesis", "include_tb": False},
    {"id": 12, "name": "breakthrough_attempt", "fen": "8/8/8/3pPk2/3P4/3K4/8/8 w - - 0 1", "objective": "investigate_fortress_hypothesis", "include_tb": True},
    {"id": 13, "name": "queen_exchange", "fen": "3qk3/8/8/8/8/8/3Q4/3K4 w - - 0 1", "objective": "evaluate_exchange", "candidate": "d2d8", "include_tb": True},
    {"id": 14, "name": "rook_trade_simplify", "fen": "4k3/8/8/8/8/8/3R4/3K3r w - - 0 1", "objective": "compare_liquidation", "candidate": "d2d8", "include_tb": True},
    {"id": 15, "name": "liq_toward_tb", "fen": "3qk3/8/8/8/8/8/3Q4/4K3 w - - 0 1", "objective": "investigate_transition", "candidate": "d2d8", "include_tb": True},
    {"id": 16, "name": "declineable_exchange", "fen": "4k3/4q3/8/8/8/8/4Q3/4K3 w - - 0 1", "objective": "investigate_transition", "candidate": "e2e7", "include_tb": True},
]


def main() -> None:
    path = resolve_stockfish_path()
    if not path:
        raise SystemExit("Stockfish not found")
    pool = EnginePool(path, size=1, threads=1, hash_mb=16, hard_timeout_s=15.0, cache_size=64)
    pool.start()
    rows = []
    t_all = time.perf_counter()
    try:
        for case in CASES:
            board = chess.Board(case["fen"])
            assert board.is_valid(), f"{case['name']}: {board.status()}"
            cand = case.get("candidate")
            if cand:
                try:
                    mv = chess.Move.from_uci(cand)
                    if mv not in board.legal_moves:
                        cand = next(iter(board.legal_moves)).uci()
                except ValueError:
                    cand = next(iter(board.legal_moves)).uci()
            t0 = time.perf_counter()
            try:
                out = analyze_endgame(
                    board,
                    pool,
                    objective=case["objective"],
                    candidate_move=cand,
                    technique_id=case.get("technique_id"),
                    include_tablebase=case.get("include_tb", False),
                )
                err = None
            except Exception as exc:  # noqa: BLE001
                out = None
                err = str(exc)
            ms = int((time.perf_counter() - t0) * 1000)
            row = {
                "id": case["id"],
                "name": case["name"],
                "fen": case["fen"],
                "objective": case["objective"],
                "ok": err is None,
                "error": err,
                "latency_ms": ms,
                "support_status": None if out is None else out.get("support_status"),
                "hypothesis_count": 0 if out is None else len(out.get("hypotheses") or []),
                "plan_count": 0 if out is None else len(out.get("plans") or []),
                "engine_calls": None if out is None else (out.get("budget") or {}).get("engine_calls"),
                "nodes_used": None if out is None else (out.get("budget") or {}).get("nodes_used"),
                "tb_probes": None if out is None else (out.get("computational") or {}).get("tablebase_probes"),
                "skill_invocations": None if out is None else (out.get("computational") or {}).get("skill_invocations"),
                "nested_strategy_note": (
                    None
                    if out is None
                    else ((out.get("transition") or {}).get("strategy_excerpt") or {}).get("nested_budget_note")
                ),
                "synthesis": "deterministic_only_llm_teaching_unvalidated",
            }
            if case.get("technique_id") and out and out.get("milestones"):
                row["milestone_statuses"] = {
                    m["subgoal_id"]: m["status"] for m in (out["milestones"].get("milestones") or [])
                }
            rows.append(row)
            print(
                f"[{case['id']:02d}] {case['name']}: ok={row['ok']} {ms}ms "
                f"status={row['support_status']} eng={row['engine_calls']} err={err}"
            )
    finally:
        pool.stop()

    luc = assess_technique_progress(chess.Board(CASES[5]["fen"]), "lucena")
    phi = assess_technique_progress(chess.Board(CASES[6]["fen"]), "philidor")
    ok_rows = [r for r in rows if r["ok"]]
    latencies = sorted(r["latency_ms"] for r in ok_rows)
    summary = {
        "phase": "8D",
        "total_ms": int((time.perf_counter() - t_all) * 1000),
        "ok_count": len(ok_rows),
        "case_count": len(rows),
        "latency_ms": {
            "min": latencies[0] if latencies else None,
            "median": latencies[len(latencies) // 2] if latencies else None,
            "max": latencies[-1] if latencies else None,
        },
        "engine_calls": {
            "min": min((r["engine_calls"] or 0) for r in ok_rows) if ok_rows else None,
            "max": max((r["engine_calls"] or 0) for r in ok_rows) if ok_rows else None,
        },
        "cases": rows,
        "lucena_shelter_status": next(m.status for m in luc.milestones if m.subgoal_id == "shelter"),
        "philidor_checks_status": next(m.status for m in phi.milestones if m.subgoal_id == "checks"),
        "llm_teaching_quality": "unvalidated",
        "notes": [
            "Measurements are deterministic investigation only.",
            "Nested analyze_strategy may use a separate SharedBudget (documented Phase 9 gap).",
            "No OpenRouter / live LLM synthesis in this script.",
        ],
    }
    out_path = Path(__file__).resolve().parents[3] / "eval" / "reports" / "phase8d_diagnostics.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2))
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Phase 6D.3 skill diagnostics + optional live 6D.2 vs 6D.3 compare."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "coach"))
sys.path.insert(0, str(ROOT / "services" / "chess-engine"))

import chess  # noqa: E402
from chess_service.skills.strategic_reasoning import analyze_strategy  # noqa: E402

OUT = Path(__file__).resolve().parent
CASES = json.loads((OUT / "diagnostic_cases.json").read_text())["cases"]

LIVE_IDS = {
    "d3_open_file_useful",
    "d3_open_file_no_entry",
    "d3_piece_improve",
    "d3_pawn_break_ok",
    "d3_pawn_break_fail",
    "d3_isolani_target",
    "d3_dev_aggression_unsound",
    "d3_near_equal",
    "d3_quiet_multiplan",
    "d3_exchange",
}


def validate_fens():
    rows = []
    for c in CASES:
        b = chess.Board(c["start_fen"])
        rows.append({"id": c["id"], "legal_moves": b.legal_moves.count()})
        for key in ("candidate_move", "comparison_move"):
            if c.get(key):
                assert chess.Move.from_uci(c[key]) in b.legal_moves, (c["id"], key, c[key])
    (OUT / "fen_validation.json").write_text(json.dumps({"ok": True, "rows": rows}, indent=2) + "\n")


def run_skill(pool):
    results = []
    for c in CASES:
        board = chess.Board(c["start_fen"])
        kwargs = {"objective": c["objective"]}
        if c.get("candidate_move"):
            kwargs["candidate_move"] = c["candidate_move"]
        if c.get("comparison_move"):
            kwargs["comparison_move"] = c["comparison_move"]
        if c.get("strategic_hypothesis"):
            kwargs["strategic_hypothesis"] = c["strategic_hypothesis"]
        if c.get("focus_squares"):
            kwargs["focus_squares"] = c["focus_squares"]
        t0 = time.monotonic()
        out = analyze_strategy(board, pool, **kwargs)
        elapsed = round(time.monotonic() - t0, 3)
        plans = out.get("plans") or []
        opps = out.get("opportunities") or []
        kinds = {o.get("kind") for o in opps}
        levels = {p.get("evidence_level") for p in plans} | {o.get("evidence_level") for o in opps}
        expect = c.get("expect") or {}
        checks = {}
        if expect.get("kinds_any"):
            checks["kinds_any"] = bool(set(expect["kinds_any"]) & kinds)
        if expect.get("levels_any"):
            checks["levels_any"] = bool(set(expect["levels_any"]) & levels)
        if expect.get("plans_min"):
            checks["plans_min"] = len(plans) >= int(expect["plans_min"])
        if expect.get("not_only_supported"):
            checks["not_only_supported"] = levels != {"supported_in_scope"}
        if expect.get("not_force_support_on_hypothesis"):
            # Hypothesis may be proposed but must not be auto-supported solely from features
            supported = [p for p in plans if p.get("evidence_level") == "supported_in_scope"
                         and "weakness" in (p.get("hypothesis") or "").lower()]
            checks["no_auto_weakness_support"] = len(supported) == 0
        if expect.get("completed"):
            checks["completed"] = True
        results.append({
            "id": c["id"],
            "control": c["control"],
            "elapsed_s": elapsed,
            "engine_calls": (out.get("budget") or {}).get("engine_calls"),
            "nodes_used": (out.get("budget") or {}).get("nodes_used"),
            "exhausted": (out.get("budget") or {}).get("exhausted"),
            "opportunity_kinds": sorted(kinds),
            "plans": [
                {
                    "objective": p.get("strategic_objective"),
                    "level": p.get("evidence_level"),
                    "hyp": p.get("hypothesis"),
                    "candidates": [
                        m.get("san") if isinstance(m, dict) else m
                        for m in (p.get("candidate_first_moves") or [])[:3]
                    ],
                }
                for p in plans[:5]
            ],
            "checks": checks,
            "pass": all(checks.values()) if checks else True,
        })
    summary = {
        "n": len(results),
        "passed": sum(1 for r in results if r["pass"]),
        "failed_ids": [r["id"] for r in results if not r["pass"]],
        "avg_engine_calls": round(sum(r.get("engine_calls") or 0 for r in results) / max(1, len(results)), 2),
        "avg_elapsed_s": round(sum(r["elapsed_s"] for r in results) / max(1, len(results)), 3),
    }
    payload = {"schema": "phase6d3_skill_diagnostic_v0", "summary": summary, "results": results}
    (OUT / "skill_diagnostic_results.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


async def live_compare():
    from coach.agent import CoachAgent
    from coach.chess_client import ChessClient
    from coach.config import Settings
    from coach.llm.openai_adapter import OpenAIAdapter
    from coach.schemas import CoachRequest, PositionRef

    base = Settings(
        chess_api_url=os.environ.get("CHESS_API_URL", "http://localhost:8064").rstrip("/"),
        knowledge_enabled=True,
        threat_analysis_enabled=True,
        tactical_mechanism_enabled=True,
    )
    if base.resolved_llm() != "openai":
        return {"skipped": True, "reason": "no openai"}
    client = ChessClient(base.chess_api_url)
    try:
        health = await client.health()
    except Exception as exc:
        return {"skipped": True, "reason": str(exc)}
    llm = OpenAIAdapter()
    cases = [c for c in CASES if c["id"] in LIVE_IDS]
    arms = {}
    for label, strategy_on in [("phase6d2_no_strategy_skill", False), ("phase6d3_with_strategy_skill", True)]:
        settings = Settings(
            chess_api_url=base.chess_api_url,
            knowledge_enabled=True,
            threat_analysis_enabled=True,
            tactical_mechanism_enabled=True,
            strategic_reasoning_enabled=strategy_on,
        )
        agent = CoachAgent(settings, client, llm)
        rows = []
        path = OUT / f"live_agent_{label}.jsonl"
        with path.open("w") as fh:
            for c in cases:
                req = CoachRequest(
                    question=c["question"],
                    position=PositionRef(start_fen=c["start_fen"], moves=[]),
                    depth="deep",
                )
                t0 = time.monotonic()
                try:
                    resp = await asyncio.wait_for(agent.ask(req), timeout=180)
                    row = {
                        "id": c["id"],
                        "label": label,
                        "strategic_reasoning_enabled": strategy_on,
                        "answer": (resp.answer or "")[:900],
                        "tools_called": resp.tools_called,
                        "used_analyze_strategy": "analyze_strategy" in (resp.tools_called or []),
                        "used_analyze_threats": "analyze_threats" in (resp.tools_called or []),
                        "used_analyze_tactics": "analyze_tactics" in (resp.tools_called or []),
                        "llm_calls": resp.usage.llm_calls if resp.usage else None,
                        "cost_usd": resp.usage.cost_usd if resp.usage else None,
                        "latency_s": round(time.monotonic() - t0, 2),
                    }
                except Exception as exc:
                    row = {
                        "id": c["id"],
                        "label": label,
                        "strategic_reasoning_enabled": strategy_on,
                        "error": str(exc),
                        "latency_s": round(time.monotonic() - t0, 2),
                    }
                rows.append(row)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                print(
                    f"live {label} {c['id']}: {row.get('latency_s') or row.get('error')} "
                    f"strategy={row.get('used_analyze_strategy')}",
                    flush=True,
                )
        arms[label] = rows
    by = {r["id"]: r for r in arms["phase6d2_no_strategy_skill"]}
    comparison = []
    for r in arms["phase6d3_with_strategy_skill"]:
        p = by.get(r["id"], {})
        comparison.append({
            "id": r["id"],
            "6d2_tools": p.get("tools_called"),
            "6d3_tools": r.get("tools_called"),
            "6d3_used_strategy": r.get("used_analyze_strategy"),
            "6d2_latency_s": p.get("latency_s"),
            "6d3_latency_s": r.get("latency_s"),
            "6d2_cost": p.get("cost_usd"),
            "6d3_cost": r.get("cost_usd"),
            "6d2_answer_preview": (p.get("answer") or "")[:220],
            "6d3_answer_preview": (r.get("answer") or "")[:220],
        })
    compare = {
        "schema": "phase6d3_live_compare_v0",
        "engine": (health.get("engine") or {}).get("name"),
        "n_cases": len(cases),
        "comparison": comparison,
        "arms": arms,
        "notes": [
            "Toggle: Settings.strategic_reasoning_enabled; Threat + Tactics + Knowledge on both arms.",
            "Cost fields may be incomplete — do not treat 0.0 as free inference.",
            "No manufactured human scores. Answers preserved for later blind eval.",
        ],
    }
    (OUT / "live_agent_compare.json").write_text(json.dumps(compare, indent=2) + "\n")
    return compare


def main():
    validate_fens()
    print("FEN validation OK")
    from chess_service.config import Settings as EngSettings
    from chess_service.engine.pool import EnginePool

    settings = EngSettings.from_env()
    pool = EnginePool(
        settings.stockfish_path,
        size=1,
        threads=settings.engine_threads,
        hash_mb=settings.engine_hash_mb,
        hard_timeout_s=settings.engine_hard_timeout_s,
        cache_size=settings.engine_cache_size,
    )
    pool.start()
    try:
        payload = run_skill(pool)
        print("Skill diagnostics:", json.dumps(payload["summary"], indent=2))
    finally:
        pool.stop()

    live: dict = {"skipped": True}
    if os.environ.get("PHASE6D3_LIVE") == "1":
        print("Running live compare...")
        live = asyncio.run(live_compare())
        print("Live:", json.dumps({k: live.get(k) for k in ("schema", "arms", "skipped", "reason") if k in live or True}, indent=2)[:2000])
    else:
        print("Skip live (set PHASE6D3_LIVE=1)")

    (OUT / "diagnostic_run_summary.json").write_text(
        json.dumps(
            {
                "schema": "phase6d3_diagnostic_run_v0",
                "summary": {"skill": payload["summary"], "live": {"skipped": live.get("skipped", False)}},
                "live": live,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()

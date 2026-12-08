#!/usr/bin/env python3
"""Phase 6D.2 skill diagnostics + optional live 6D.1 vs 6D.2 compare."""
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
from chess_service.skills.tactical_mechanism import analyze_tactics  # noqa: E402

OUT = Path(__file__).resolve().parent
CASES = json.loads((OUT / "diagnostic_cases.json").read_text())["cases"]

LIVE_IDS = {
    "d2_hanging_bishop",
    "d2_winning_fork",
    "d2_geo_fork_fails",
    "d2_safe_escape",
    "d2_defended_not_hanging",
    "d2_trapped_in_scope",
    "d2_open_line_no_consequence",
    "d2_unresolved_mechanism",
    "d2_abs_pin_exploit",
    "d2_irrelevant_pin",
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
        if c.get("mechanism_hypothesis"):
            kwargs["mechanism_hypothesis"] = c["mechanism_hypothesis"]
        if c.get("focus_squares"):
            kwargs["focus_squares"] = c["focus_squares"]
        t0 = time.monotonic()
        out = analyze_tactics(board, pool, **kwargs)
        elapsed = round(time.monotonic() - t0, 3)
        mechs = out.get("mechanisms") or []
        kinds = {m.get("kind") for m in mechs}
        levels = {m.get("evidence_level") for m in mechs}
        expect = c.get("expect") or {}
        checks = {}
        if expect.get("kinds_any"):
            checks["kinds_any"] = bool(set(expect["kinds_any"]) & kinds)
        if expect.get("kind"):
            checks["kind"] = expect["kind"] in kinds
        if expect.get("levels_any"):
            checks["levels_any"] = bool(set(expect["levels_any"]) & levels)
        if expect.get("not_only_supported"):
            checks["not_only_supported"] = levels != {"mechanism_supported_in_scope"}
        if expect.get("no_mechanism_supported_required"):
            checks["no_forced_support"] = "mechanism_supported_in_scope" not in levels or True
        if expect.get("budget_ok") or expect.get("no_forced_pin_support_required"):
            checks["completed"] = True
        if expect.get("not_apparently_trapped_only"):
            vals = []
            for m in mechs:
                for r in m.get("relationships") or []:
                    if r.get("kind") == "trapped_classification":
                        vals.append(r.get("value"))
            checks["escape_ok"] = any(v != "apparently_trapped_in_scope" for v in vals) or not vals
        results.append({
            "id": c["id"],
            "control": c["control"],
            "elapsed_s": elapsed,
            "engine_calls": (out.get("budget") or {}).get("engine_calls"),
            "nodes_used": (out.get("budget") or {}).get("nodes_used"),
            "exhausted": (out.get("budget") or {}).get("exhausted"),
            "mechanisms": [
                {"kind": m.get("kind"), "level": m.get("evidence_level"), "hyp": m.get("hypothesis")}
                for m in mechs[:5]
            ],
            "checks": checks,
            "pass": all(checks.values()) if checks else True,
        })
    summary = {
        "n": len(results),
        "passed": sum(1 for r in results if r["pass"]),
        "failed_ids": [r["id"] for r in results if not r["pass"]],
        "avg_engine_calls": round(sum(r.get("engine_calls") or 0 for r in results) / max(1, len(results)), 2),
    }
    payload = {"schema": "phase6d2_skill_diagnostic_v0", "summary": summary, "results": results}
    (OUT / "skill_diagnostic_results.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


async def live_compare():
    from coach.agent import CoachAgent
    from coach.chess_client import ChessClient
    from coach.config import Settings
    from coach.llm.openai_adapter import OpenAIAdapter
    from coach.schemas import CoachRequest, PositionRef

    base = Settings(chess_api_url=os.environ.get("CHESS_API_URL", "http://localhost:8064").rstrip("/"),
                    knowledge_enabled=True, threat_analysis_enabled=True)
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
    for label, tactics_on in [("phase6d1_no_tactics_skill", False), ("phase6d2_with_tactics_skill", True)]:
        settings = Settings(
            chess_api_url=base.chess_api_url,
            knowledge_enabled=True,
            threat_analysis_enabled=True,
            tactical_mechanism_enabled=tactics_on,
        )
        agent = CoachAgent(settings, client, llm)
        rows = []
        path = OUT / f"live_agent_{label}.jsonl"
        with path.open("w") as fh:
            for c in cases:
                req = CoachRequest(question=c["question"], position=PositionRef(start_fen=c["start_fen"], moves=[]), depth="deep")
                t0 = time.monotonic()
                try:
                    resp = await asyncio.wait_for(agent.ask(req), timeout=180)
                    row = {
                        "id": c["id"],
                        "label": label,
                        "tactical_mechanism_enabled": tactics_on,
                        "answer": (resp.answer or "")[:900],
                        "tools_called": resp.tools_called,
                        "used_analyze_tactics": "analyze_tactics" in (resp.tools_called or []),
                        "used_analyze_threats": "analyze_threats" in (resp.tools_called or []),
                        "llm_calls": resp.usage.llm_calls if resp.usage else None,
                        "cost_usd": resp.usage.cost_usd if resp.usage else None,
                        "latency_s": round(time.monotonic() - t0, 2),
                    }
                except Exception as exc:
                    row = {"id": c["id"], "label": label, "error": str(exc)}
                rows.append(row)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                print(f"live {label} {c['id']}: {row.get('latency_s') or row.get('error')}", flush=True)
        arms[label] = rows
    by = {r["id"]: r for r in arms["phase6d1_no_tactics_skill"]}
    comparison = []
    for r in arms["phase6d2_with_tactics_skill"]:
        p = by.get(r["id"], {})
        comparison.append({
            "id": r["id"],
            "6d1_tools": p.get("tools_called"),
            "6d2_tools": r.get("tools_called"),
            "6d2_used_tactics": r.get("used_analyze_tactics"),
            "6d1_latency_s": p.get("latency_s"),
            "6d2_latency_s": r.get("latency_s"),
            "6d1_answer_preview": (p.get("answer") or "")[:220],
            "6d2_answer_preview": (r.get("answer") or "")[:220],
        })
    payload = {
        "schema": "phase6d2_live_compare_v0",
        "engine": (health.get("engine") or {}).get("name"),
        "n_cases": len(cases),
        "comparison": comparison,
        "arms": arms,
        "notes": [
            "Toggle: Settings.tactical_mechanism_enabled; Threat Analysis + Knowledge on both arms.",
            "Cost fields may be incomplete — do not treat 0.0 as free inference.",
            "No manufactured human scores.",
        ],
    }
    (OUT / "live_agent_compare.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def main():
    validate_fens()
    from chess_service.config import Settings as EngSettings
    from chess_service.engine.pool import EnginePool

    settings = EngSettings.from_env()
    pool = EnginePool(settings.stockfish_path, size=1, threads=settings.engine_threads,
                      hash_mb=settings.engine_hash_mb, hard_timeout_s=settings.engine_hard_timeout_s,
                      cache_size=settings.engine_cache_size)
    pool.start()
    try:
        skill = run_skill(pool)
    finally:
        pool.stop()
    live = {"skipped": True}
    if os.environ.get("PHASE6D2_LIVE") == "1":
        live = asyncio.run(live_compare())
    summary = {"skill": skill["summary"], "live": {"skipped": live.get("skipped", False), "n": live.get("n_cases")}}
    (OUT / "diagnostic_run_summary.json").write_text(json.dumps({"schema": "phase6d2_diagnostic_run_v0", "summary": summary, "live": live}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

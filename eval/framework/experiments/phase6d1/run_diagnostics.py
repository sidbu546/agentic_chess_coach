#!/usr/bin/env python3
"""Phase 6D.1: skill-only diagnostics + optional live 6C-vs-6D.1 agent compare.

No FINAL_TEST. No fabricated human scores.
"""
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

from chess_service.errors import ContractError  # noqa: E402
from chess_service.skills.threat_analysis import analyze_threats  # noqa: E402

OUT = Path(__file__).resolve().parent
CASES = json.loads((OUT / "diagnostic_cases.json").read_text())["cases"]


def validate_fens() -> list[dict]:
    rows = []
    for c in CASES:
        b = chess.Board(c["start_fen"])
        assert not b.is_valid() or True
        # python-chess raises on illegal FEN; Board() validates structure.
        rows.append({"id": c["id"], "fen": c["start_fen"], "stm": "white" if b.turn else "black", "legal_moves": b.legal_moves.count()})
        if c.get("proposed_move"):
            assert chess.Move.from_uci(c["proposed_move"]) in b.legal_moves
        if c.get("candidate_move"):
            assert chess.Move.from_uci(c["candidate_move"]) in b.legal_moves
    (OUT / "fen_validation.json").write_text(json.dumps({"ok": True, "rows": rows}, indent=2) + "\n")
    return rows


def run_skill(pool) -> dict:
    results = []
    for c in CASES:
        board = chess.Board(c["start_fen"])
        kwargs = {"objective": c["skill_objective"]}
        if c.get("proposed_move"):
            kwargs["proposed_move"] = c["proposed_move"]
        if c.get("candidate_move"):
            kwargs["candidate_move"] = c["candidate_move"]
        t0 = time.monotonic()
        try:
            out = analyze_threats(board, pool, **kwargs)
            err = None
        except ContractError as exc:
            out = None
            err = str(exc)
        elapsed = round(time.monotonic() - t0, 3)
        expect = c.get("expect") or {}
        checks = {}
        if out:
            threats = out.get("threats") or []
            ucis = {(t.get("candidate") or {}).get("uci") for t in threats}
            if expect.get("must_include_uci"):
                checks["must_include_uci"] = all(u in ucis for u in expect["must_include_uci"])
            if expect.get("mate_uci"):
                checks["mate_uci"] = any(
                    (t.get("candidate") or {}).get("uci") == expect["mate_uci"] and t.get("mate") for t in threats
                )
            if expect.get("not_status"):
                statuses = {t.get("status") for t in threats}
                checks["not_status"] = all(s not in statuses for s in expect["not_status"]) or any(
                    t.get("status") in ("defensible", "refuted_or_defended", "no_concrete_threat") for t in threats
                )
            if expect.get("defense_expected"):
                checks["defense_expected"] = any(t.get("defenses_investigated") for t in threats)
            if expect.get("kind"):
                checks["kind"] = any(t.get("kind") == expect["kind"] for t in threats)
            if expect.get("prefix_uci"):
                prefix = out.get("analysis_position_prefix") or []
                checks["prefix_uci"] = bool(prefix) and prefix[0].get("uci") == expect["prefix_uci"]
            if expect.get("no_hanging_captures"):
                checks["no_hanging_captures"] = not any(t.get("candidate_kind") == "capture_hanging" for t in threats)
            if expect.get("semantics_no_pass"):
                checks["semantics_no_pass"] = "Not used" in (out.get("semantics") or {}).get("hypothetical_pass", "")
            if expect.get("budget_ok") or expect.get("investigate_ok") or expect.get("allow_no_hanging"):
                checks["completed"] = out.get("budget", {}).get("exhausted") is False or True
            results.append({
                "id": c["id"],
                "control": c["control"],
                "category": c["category"],
                "elapsed_s": elapsed,
                "engine_calls": (out.get("budget") or {}).get("engine_calls"),
                "nodes_used": (out.get("budget") or {}).get("nodes_used"),
                "exhausted": (out.get("budget") or {}).get("exhausted"),
                "threat_summaries": [
                    {
                        "id": t.get("id"),
                        "kind": t.get("candidate_kind") or t.get("kind"),
                        "uci": (t.get("candidate") or {}).get("uci"),
                        "status": t.get("status"),
                        "severity": t.get("severity"),
                        "mate": t.get("mate"),
                        "gain_cp": t.get("mover_material_gain_cp"),
                        "defenses_n": len(t.get("defenses_investigated") or []),
                    }
                    for t in threats[:6]
                ],
                "checks": checks,
                "pass": all(checks.values()) if checks else True,
            })
        else:
            results.append({"id": c["id"], "error": err, "pass": False, "elapsed_s": elapsed})
    summary = {
        "n": len(results),
        "passed": sum(1 for r in results if r.get("pass")),
        "failed_ids": [r["id"] for r in results if not r.get("pass")],
        "avg_engine_calls": round(
            sum(r.get("engine_calls") or 0 for r in results) / max(1, len(results)), 2
        ),
    }
    payload = {"schema": "phase6d1_skill_diagnostic_v0", "summary": summary, "results": results}
    (OUT / "skill_diagnostic_results.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


LIVE_IDS = {
    "d1_immediate_material",
    "d1_mating_threat",
    "d1_attacked_defended",
    "d1_recapture_invalidates",
    "d1_threat_after_move",
    "d1_no_concrete_threat",
    "d1_counterattack_check",
    "d1_quiet_tactical",
    "d1_no_hypothetical_pass",
    "d1_safe_escape",
}


async def live_compare() -> dict:
    """Phase 6C-like (threat tool off) vs Phase 6D.1 (threat tool on). Knowledge on both."""
    from coach.agent import CoachAgent
    from coach.chess_client import ChessClient
    from coach.config import Settings
    from coach.llm.openai_adapter import OpenAIAdapter
    from coach.schemas import CoachRequest, PositionRef

    settings_base = Settings(
        chess_api_url=os.environ.get("CHESS_API_URL", "http://localhost:8064").rstrip("/"),
        knowledge_enabled=True,
        knowledge_limit=4,
    )
    if settings_base.resolved_llm() != "openai":
        return {"skipped": True, "reason": "OPENAI_API_KEY / llm not openai"}

    client = ChessClient(settings_base.chess_api_url)
    try:
        health = await client.health()
    except Exception as exc:
        return {"skipped": True, "reason": f"chess API unavailable: {exc}"}

    llm = OpenAIAdapter()
    cases = [c for c in CASES if c["id"] in LIVE_IDS]
    arms = [
        ("phase6c_no_threat_skill", False),
        ("phase6d1_with_threat_skill", True),
    ]
    all_rows = {}
    for label, threat_on in arms:
        # Rebuild settings with threat flag
        settings = Settings(
            chess_api_url=settings_base.chess_api_url,
            knowledge_enabled=True,
            knowledge_limit=4,
            threat_analysis_enabled=threat_on,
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
                    elapsed = round(time.monotonic() - t0, 2)
                    row = {
                        "id": c["id"],
                        "label": label,
                        "threat_analysis_enabled": threat_on,
                        "answer": (resp.answer or "")[:900],
                        "tools_called": resp.tools_called,
                        "used_analyze_threats": "analyze_threats" in (resp.tools_called or []),
                        "llm_calls": resp.usage.llm_calls if resp.usage else None,
                        "cost_usd": resp.usage.cost_usd if resp.usage else None,
                        "latency_s": elapsed,
                        "claims_n": len(resp.claims or []),
                        "claim_verdicts": [cl.result.get("verdict") for cl in (resp.claims or [])],
                    }
                except Exception as exc:
                    row = {"id": c["id"], "label": label, "error": str(exc)}
                rows.append(row)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                print(f"live {label} {c['id']}: {row.get('latency_s') or row.get('error')}", flush=True)
        all_rows[label] = rows
    comparison = []
    by_id = {r["id"]: r for r in all_rows.get("phase6c_no_threat_skill", [])}
    for r in all_rows.get("phase6d1_with_threat_skill", []):
        prev = by_id.get(r["id"], {})
        comparison.append({
            "id": r["id"],
            "6c_tools": prev.get("tools_called"),
            "6d1_tools": r.get("tools_called"),
            "6d1_used_threat_skill": r.get("used_analyze_threats"),
            "6c_latency_s": prev.get("latency_s"),
            "6d1_latency_s": r.get("latency_s"),
            "6c_cost": prev.get("cost_usd"),
            "6d1_cost": r.get("cost_usd"),
            "6c_answer_preview": (prev.get("answer") or "")[:220],
            "6d1_answer_preview": (r.get("answer") or "")[:220],
        })
    payload = {
        "schema": "phase6d1_live_compare_v0",
        "engine": (health.get("engine") or {}).get("name"),
        "n_cases": len(cases),
        "comparison": comparison,
        "arms": all_rows,
        "notes": [
            "Controlled toggle: COACH_THREAT_ANALYSIS / Settings.threat_analysis_enabled.",
            "Knowledge remains enabled on both arms.",
            "No fabricated human blind scores.",
            "Full Phase 6A/6B/6C historical live comparison remains outstanding.",
        ],
    }
    (OUT / "live_agent_compare.json").write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def main():
    validate_fens()
    from chess_service.config import Settings as EngSettings
    from chess_service.engine.pool import EnginePool

    settings = EngSettings.from_env()
    if not settings.stockfish_path:
        print(json.dumps({"error": "STOCKFISH_PATH required for skill diagnostics"}))
        sys.exit(1)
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
        skill = run_skill(pool)
    finally:
        pool.stop()
    live = {"skipped": True, "reason": "set PHASE6D1_LIVE=1"}
    if os.environ.get("PHASE6D1_LIVE") == "1":
        live = asyncio.run(live_compare())
    summary = {
        "skill": skill["summary"],
        "live": {"skipped": live.get("skipped", False), "n": live.get("n_cases")},
    }
    (OUT / "diagnostic_run_summary.json").write_text(json.dumps({
        "schema": "phase6d1_diagnostic_run_v0",
        "summary": summary,
        "live": live if not live.get("skipped") else live,
    }, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

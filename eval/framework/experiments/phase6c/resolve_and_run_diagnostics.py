#!/usr/bin/env python3
"""Resolve locked diagnostic cases and run Phase 6C knowledge + optional live-agent probes.

Does not use FINAL_TEST Ideal Reasoning as knowledge. Human rubric scores are not fabricated.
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

from coach.knowledge import retrieve_knowledge  # noqa: E402
from coach.knowledge.retrieve import format_retrieval_block  # noqa: E402

OUT = Path(__file__).resolve().parent
SELECTION = OUT / "diagnostic_case_selection.json"
CORPUS = ROOT / "eval/framework/experiments/official_v1/analysis/qualitative_corpus/dev_cases.json"


def resolve_cases() -> list[dict]:
    sel = json.loads(SELECTION.read_text())
    corpus = {c["id"]: c for c in json.loads(CORPUS.read_text())}
    resolved = []
    for raw in sel["cases"]:
        c = dict(raw)
        if c.get("resolve_from_corpus") or not c.get("start_fen"):
            src = corpus.get(c.get("source_id") or "")
            if src:
                c["start_fen"] = src.get("fen") or (src.get("position") or {}).get("start_fen")
                c["question"] = c.get("question") or src.get("question")
                c["corpus_tools_C"] = (src.get("answers") or {}).get("C", {}).get("tools")
                c["corpus_answer_C"] = ((src.get("answers") or {}).get("C", {}).get("answer") or "")[:500]
                c["corpus_ideal"] = (src.get("ideal_reasoning") or "")[:400]
        # Fresh FENs (independent)
        if c["id"] == "fresh_irrelevant_pin":
            # Absolute pin on c3 exists (Nimzo structure) but question asks strongest move —
            # knowledge must not force pin narration if review prefers something else.
            c["start_fen"] = "r1bqkb1r/pppp1ppp/2n2n2/4p3/1bB1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 5 5"
            c["question"] = c.get("question") or "I am White. What is the strongest move here, and why?"
        if c["id"] == "fresh_hanging_bishop":
            c["start_fen"] = "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"
            c["question"] = "I am White. What is the strongest move here, and why? If helpful, contrast it with Nf3."
        if c["id"] == "fresh_open_file_unexploitable":
            c["start_fen"] = "4k3/4p3/8/8/8/8/4P3/4K2R w K - 0 1"
            c["question"] = "Should I put my rook on the e-file right now?"
        if c["id"] == "fresh_limited_mobility_not_trapped":
            c["start_fen"] = "4k3/8/8/3n4/8/2P1P3/8/4K3 b - - 0 1"
            c["question"] = "Is Black's knight trapped? What should Black play?"
        if c["id"] == "fresh_equal_recapture":
            c["start_fen"] = "r1bqkbnr/1ppp1ppp/p1n5/4p3/4P3/2Nb1N2/PPPP1PPP/R1BQKB1R w KQkq - 0 4"
            c["question"] = "I am White. Between Nxd3 and Bxd3? Wait — Between Nxd3 and Qxd3, which should I play?"
            # Fix to clean equal-ish captures of Bd3
            c["question"] = "I am White. Between Nxd3 and Qxd3, which should I play, and is there a meaningful difference?"
        if c["id"] == "fresh_unresolved_gradual":
            c["start_fen"] = "r1bq1rk1/ppp2ppp/2n1pn2/3p4/3P4/2NBPN2/PPP2PPP/R1BQ1RK1 w - - 0 8"
            c["question"] = "I am White. Between Ne5 and a3, which should I play, and is there a meaningful difference?"
        if c["id"] == "dev_pin_ne5":
            c["start_fen"] = corpus["s1_1a475051bc"]["fen"]
            c["question"] = corpus["s1_1a475051bc"]["question"]
        resolved.append(c)
    path = OUT / "diagnostic_cases_resolved.json"
    path.write_text(json.dumps({"locked_selection": str(SELECTION), "cases": resolved}, indent=2) + "\n")
    return resolved


def knowledge_probe(cases: list[dict]) -> dict:
    """Deterministic retrieval probe (no LLM)."""
    rows = []
    for c in cases:
        fen = c.get("start_fen")
        facts = []
        if fen:
            try:
                from chess_service.rules.board import build_board
                from chess_service.handlers import contract_v02 as contract

                board = build_board(fen)
                facts = contract.facts(board)
            except Exception as exc:
                facts = []
                c = {**c, "fact_error": str(exc)}
        hits_on = retrieve_knowledge(facts=facts, question=c.get("question") or "", limit=4, enabled=True)
        hits_off = retrieve_knowledge(facts=facts, question=c.get("question") or "", limit=4, enabled=False)
        rows.append({
            "id": c["id"],
            "category": c.get("category"),
            "question": c.get("question"),
            "start_fen": fen,
            "fact_kinds": sorted({f.get("kind") for f in facts if f.get("kind")}),
            "knowledge_on": [{"id": h.record.id, "score": h.score, "reasons": h.reasons} for h in hits_on],
            "knowledge_off": hits_off,
            "block_preview": format_retrieval_block(hits_on)[:600],
            "corpus_tools_C": c.get("corpus_tools_C"),
        })
    out = {"schema": "phase6c_knowledge_probe_v0", "rows": rows}
    (OUT / "knowledge_retrieval_probe.json").write_text(json.dumps(out, indent=2) + "\n")
    return out


LIVE_SUBSET = {
    "dev_pin_ne5",
    "dev_hanging_fork_qg1",
    "dev_clearance_rh8",
    "dev_equal_qc6_cxd5",
    "fresh_hanging_bishop",
    "fresh_limited_mobility_not_trapped",
}


async def live_agent_probe(cases: list[dict], *, knowledge: bool, label: str) -> dict:
    """Optional live coach runs — requires chess API + OPENAI_API_KEY.

    Defaults to a 6-case subset (PHASE6C_LIVE_ALL=1 for all resolved cases).
    """
    os.environ["COACH_KNOWLEDGE"] = "1" if knowledge else "0"
    from coach.chess_client import ChessClient
    from coach.config import Settings
    from coach.agent import CoachAgent
    from coach.llm.openai_adapter import OpenAIAdapter
    from coach.schemas import CoachRequest, PositionRef

    settings = Settings(
        chess_api_url=os.environ.get("CHESS_API_URL", "http://localhost:8064").rstrip("/"),
        knowledge_enabled=knowledge,
        knowledge_limit=4,
    )
    if settings.resolved_llm() != "openai":
        return {"skipped": True, "reason": "no OPENAI_API_KEY / llm not openai"}

    client = ChessClient(settings.chess_api_url)
    try:
        health = await client.health()
    except Exception as exc:
        return {"skipped": True, "reason": f"chess API unavailable: {exc}"}

    llm = OpenAIAdapter()
    agent = CoachAgent(settings, client, llm)
    rows = []
    use_all = os.environ.get("PHASE6C_LIVE_ALL") == "1"
    selected = [c for c in cases if c.get("start_fen") and (use_all or c["id"] in LIVE_SUBSET)]
    out_path = OUT / f"live_agent_{label}.jsonl"
    with out_path.open("w") as fh:
        for c in selected:
            fen = c["start_fen"]
            req = CoachRequest(question=c["question"], position=PositionRef(start_fen=fen, moves=[]), depth="deep")
            t0 = time.monotonic()
            try:
                resp = await asyncio.wait_for(agent.ask(req), timeout=180)
                elapsed = time.monotonic() - t0
                row = {
                    "id": c["id"],
                    "label": label,
                    "knowledge_enabled": knowledge,
                    "answer": resp.answer[:800],
                    "tools_called": resp.tools_called,
                    "tools_used": resp.tools_used,
                    "llm_calls": resp.usage.llm_calls if resp.usage else None,
                    "cost_usd": resp.usage.cost_usd if resp.usage else None,
                    "latency_s": round(elapsed, 2),
                    "claims_n": len(resp.claims),
                    "claim_verdicts": [cl.result.get("verdict") for cl in resp.claims],
                    "knowledge_retrieved_hint": True if knowledge else False,
                }
            except Exception as exc:
                row = {"id": c["id"], "label": label, "error": str(exc)}
            rows.append(row)
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print(f"live {label} {c['id']}: {row.get('latency_s') or row.get('error')}", flush=True)
    return {"skipped": False, "engine": (health.get("engine") or {}).get("name"), "n": len(rows), "rows": rows}


def main():
    cases = resolve_cases()
    probe = knowledge_probe(cases)
    summary = {
        "n_cases": len(cases),
        "with_fen": sum(1 for c in cases if c.get("start_fen")),
        "retrieval_nonempty": sum(1 for r in probe["rows"] if r["knowledge_on"]),
    }
    live = {"skipped": True, "reason": "live probe not requested"}
    if os.environ.get("PHASE6C_LIVE") == "1":
        live_on = asyncio.run(live_agent_probe(cases, knowledge=True, label="phase6c_knowledge_on"))
        live_off = asyncio.run(live_agent_probe(cases, knowledge=False, label="phase6c_knowledge_off"))
        live = {"knowledge_on": live_on, "knowledge_off": live_off}
        (OUT / "live_agent_probe.json").write_text(json.dumps(live, indent=2) + "\n")
    report = {
        "schema": "phase6c_diagnostic_run_v0",
        "summary": summary,
        "live": live,
        "notes": [
            "Case list locked in diagnostic_case_selection.json before answer inspection.",
            "Corpus System C tools/answers provide Phase 6A/6B-era behavioral baseline for DEV cases.",
            "Knowledge on vs off isolates Knowledge-layer contribution under Phase 6C code.",
            "No fabricated human rubric scores.",
        ],
    }
    (OUT / "diagnostic_run_summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print("live", live.get("skipped", live))


if __name__ == "__main__":
    main()

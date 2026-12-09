#!/usr/bin/env python3
"""Phase 9C development diagnostics: selection + optional live explanation."""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase9c_diagnostics.json"
CHESS = os.environ.get("CHESS_API_URL", "http://127.0.0.1:8064").rstrip("/")
COACH = os.environ.get("COACH_API_URL", "http://127.0.0.1:8065").rstrip("/")

SCHOLAR = """[Event "Phase9C"]\n[Result "1-0"]\n\n1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0"""


async def analyze_game(client: httpx.AsyncClient, pgn: str) -> dict:
    r = await client.post(
        f"{CHESS}/v1/analyze-game",
        json={
            "pgn": pgn,
            "config": {
                "stage1_depth": 10,
                "stage1_multipv": 3,
                "stage2_depth": 14,
                "stage2_multipv": 3,
                "stage2_max_positions": 8,
                "search_order": "forward",
                "include_opening_context": True,
                "include_endgame_context": True,
            },
        },
        timeout=120,
    )
    r.raise_for_status()
    job = r.json()
    jid = job["job_id"]
    for _ in range(80):
        g = await client.get(f"{CHESS}/v1/analyze-game/{jid}", timeout=30)
        g.raise_for_status()
        body = g.json()
        if body.get("status") in ("completed", "failed", "cancelled"):
            return body
        await asyncio.sleep(0.25)
    raise RuntimeError("analyze-game timeout")


async def main() -> None:
    report: dict = {
        "phase": "9C",
        "provider_note": None,
        "games": {},
        "selection": {},
        "live_explanation": None,
        "errors": [],
    }
    base = os.environ.get("OPENAI_BASE_URL", "")
    if "openrouter" in base.lower():
        report["provider_note"] = (
            "Local COACH env currently points OPENAI_BASE_URL at OpenRouter; "
            "Phase 9C baseline requires Direct OpenAI. Live Sol attempt may still run via that route "
            "but is not a Direct OpenAI product run."
        )
    async with httpx.AsyncClient() as client:
        try:
            job = await analyze_game(client, SCHOLAR)
            review = (job.get("result") or {}).get("review_report") or {}
            report["game"] = {
                "pgn": "scholars_mate_sample",
                "status": job.get("status"),
                "move_count": (job.get("game") or {}).get("move_count"),
                "has_review": bool(review),
                "classification_counts": (review.get("classification_counts") or {}).get("total"),
            }
            # Local selection (no LLM)
            from coach.game_explanations.selection import select_instructional_moments

            moments, episodes, compact = select_instructional_moments(review, max_moments=6)
            report["selection"] = {
                "moments": [
                    {
                        "ply": m["ply"],
                        "san": m.get("san"),
                        "label": m.get("classification_label"),
                        "question": m.get("investigation_question"),
                        "reasons": m.get("selection_reasons"),
                    }
                    for m in moments
                ],
                "episodes": episodes,
                "overview": compact.get("opening"),
            }
            # Live explanation via coach API
            t0 = time.time()
            er = await client.post(
                f"{COACH}/v1/game-explanations",
                json={
                    "review_report": review,
                    "game": job.get("game"),
                    "analysis_job_id": job.get("job_id"),
                    "perspective": "observer",
                    "player_id": "p_phase9c_diag",
                    "max_moments": 4,
                    "force": True,
                },
                timeout=300,
            )
            if er.status_code >= 400:
                report["errors"].append({"live": er.status_code, "body": er.text[:500]})
            else:
                body = er.json()
                art = body.get("artifact") or {}
                report["live_explanation"] = {
                    "status": body.get("status"),
                    "explanation_id": body.get("explanation_id"),
                    "reused": body.get("reused"),
                    "elapsed_s": round(time.time() - t0, 3),
                    "narrative": (art.get("narrative") or {}).get("summary"),
                    "moments": [
                        {
                            "ply": m.get("ply"),
                            "san": m.get("san"),
                            "label": m.get("classification_label"),
                            "text": ((m.get("findings") or [{}])[0].get("text")),
                            "mechanism": ((m.get("findings") or [{}])[0].get("mechanism")),
                            "discrepancy": m.get("classification_discrepancy"),
                        }
                        for m in (art.get("selected_moments") or [])
                    ],
                    "lessons": art.get("lessons"),
                    "strengths": art.get("strengths"),
                    "uncertainty": art.get("uncertainty"),
                    "diagnostics": art.get("diagnostics"),
                    "model": art.get("model"),
                }
        except Exception as exc:
            report["errors"].append(str(exc))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2))
    print(json.dumps({"wrote": str(OUT), "errors": report["errors"], "live": (report.get("live_explanation") or {}).get("status")}))


if __name__ == "__main__":
    # Fix accidental syntax if any
    asyncio.run(main())

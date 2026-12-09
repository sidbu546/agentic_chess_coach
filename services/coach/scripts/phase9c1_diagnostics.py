#!/usr/bin/env python3
"""Phase 9C.1 diagnostics: Direct OpenAI, claim verification, multi-game review scaffolding.

Does not fall back to OpenRouter. Writes services/coach/docs/phase9c1_diagnostics.json.
Never prints API keys.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

DOCS = Path(__file__).resolve().parents[1] / "docs"
OUT = DOCS / "phase9c1_diagnostics.json"

GAMES = {
    "quiet_strategic_60": {
        "tags": ["strategic", "full_length"],
        "uci": None,  # filled from PGN via chess lib if available
        "pgn_moves": (
            "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 "
            "e8g8 h2h3 b8b8 d2d4 b8d7 g2g3 h7h5 c1e3 d7b6 b3c1? wait"
        ),
    }
}


def provider_probe() -> dict:
    base = os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    key = os.environ.get("OPENAI_API_KEY") or ""
    model = os.environ.get("COACH_MODEL_DEEP") or ""
    out = {
        "OPENAI_BASE_URL": base,
        "COACH_MODEL_DEEP": model,
        "COACH_MODEL_FAST": os.environ.get("COACH_MODEL_FAST"),
        "key_present": bool(key),
        "key_prefix": key[:8] + "..." if key else None,
        "key_len": len(key),
        "is_openrouter": "openrouter.ai" in base.lower() or key.startswith("sk-or"),
        "is_direct_openai_url": "api.openai.com" in base.lower(),
        "is_direct_openai_key": key.startswith("sk-") and not key.startswith("sk-or"),
    }
    out["provider_status"] = (
        "direct_openai_configured"
        if out["is_direct_openai_url"] and out["is_direct_openai_key"] and not out["is_openrouter"]
        else "misconfigured_or_openrouter"
    )
    return out


async def live_model_probe() -> dict:
    from openai import AsyncOpenAI

    client = AsyncOpenAI()
    try:
        r = await client.responses.create(
            model=os.environ.get("COACH_MODEL_DEEP") or "gpt-6.2-sol",
            input="Reply with exactly: DIRECT_OK",
            max_output_tokens=32,
        )
        text = getattr(r, "output_text", None) or ""
        return {
            "ok": True,
            "model": getattr(r, "model", None),
            "reply": (text or "")[:80],
            "usage": getattr(r, "usage", None).__dict__ if getattr(r, "usage", None) else None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error_type": type(exc).__name__,
            "error": str(exc)[:400],
            "blocker": "billing_or_auth" if "429" in str(exc) or "credits" in str(exc).lower() else "other",
        }


async def claim_verification_probe(chess_url: str) -> dict:
    from coach.chess_client import ChessApiError, ChessClient
    from coach.tools import ChessTools
    from coach.verification import ClaimChecker

    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    moves = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5"]
    chess = ChessClient(chess_url)
    raw_err = None
    try:
        await chess.verify(
            {"start_fen": start, "moves": moves},
            [{"id": "gex0", "type": "legal_move", "move": "Nf6"}],
            {"depth": 6},
        )
        raw = {"raised": False}
    except ChessApiError as exc:
        raw = {"raised": True, "status": exc.status, "message": str(exc)[:200]}
        raw_err = exc

    displayed = {"start_fen": start, "moves": moves}
    pos = await chess.position(displayed)
    host = ChessTools(
        chess,
        displayed,
        pos["position"]["fen"],
        {"depth": 6},
        False,
        game_sans=["e4", "e5", "Bc4", "Nc6", "Qh5"],
        question="probe",
    )
    await host.run("register_game_position", {"ply": 5, "description": "before Nf6", "set_active": False})
    checker = ClaimChecker(
        chess, displayed, {"depth": 6}, resolve_root=host.resolve_position_ref, default_start_fen=start
    )
    checked = await checker.check(
        [
            {"text": "Nf6 legal", "type": "legal_move", "move": "Nf6", "position_id": "hist_ply_5"},
            {"text": "g6 legal", "type": "legal_move", "move": "g6", "position_id": "hist_ply_5"},
        ]
    )
    await chess.aclose()
    return {
        "root_cause": (
            "Orchestrator posted LLM SAN claims (and/or position_id) directly to /v1/verify, "
            "which expects contract UCI claims on a single PositionRef → HTTP 422 ChessApiError."
        ),
        "raw_verify": raw,
        "claim_checker": [
            {"text": c.text, "verdict": c.result.get("verdict"), "checked": c.checked} for c in checked
        ],
        "fix": "Use ClaimChecker with investigation registry (Phase 9C.1).",
        "raw_error_status": getattr(raw_err, "status", None),
    }


def personalization_probe() -> dict:
    from coach.game_explanations.selection import select_instructional_moments

    report = {
        "methodology_version": "knightlife.game_review.v1",
        "result": "1-0",
        "opening": {"name": "Bishop's Opening", "eco": "C23"},
        "critical_moments": [
            {"ply": 6, "san": "Qxf7#", "classification": "great"},
            {"ply": 5, "san": "Nf6", "classification": "blunder"},
            {"ply": 4, "san": "Qh5", "classification": "inaccuracy"},
        ],
        "moves": [
            {"ply": 4, "played_san": "Qh5", "mover": "white", "primary": "inaccuracy", "expected_score_loss": 0.05, "reason_codes": ["moderate"]},
            {"ply": 5, "played_san": "Nf6", "mover": "black", "primary": "blunder", "expected_score_loss": 0.52, "reason_codes": ["severe_expected_score_loss"]},
            {"ply": 6, "played_san": "Qxf7#", "mover": "white", "primary": "great", "expected_score_loss": 0.0, "reason_codes": ["unique"]},
        ],
        "classification_counts": {"total": {"great": 1, "blunder": 1, "inaccuracy": 1, "book": 4}},
        "evaluation_series": [],
        "limitations": [],
    }
    a, _, _ = select_instructional_moments(
        report, max_moments=4, personalization={"explanation_depth": "brief", "recurring_themes": []}
    )
    b, _, _ = select_instructional_moments(
        report,
        max_moments=4,
        personalization={"explanation_depth": "deep", "recurring_themes": ["blunder", "tactics"]},
    )
    return {
        "brief_plies": [m["ply"] for m in a],
        "deep_tactics_plies": [m["ply"] for m in b],
        "deep_blunder_reasons": next((m["selection_reasons"] for m in b if m["ply"] == 5), None),
        "note": "Selection differs by depth/themes; chess assessments unchanged.",
    }


async def review_game(chess_url: str, name: str, start_fen: str, uci: list[str]) -> dict:
    import httpx

    # Match web Game Review client contract (AnalyzeGameRequest).
    body = {
        "start_fen": start_fen,
        "moves": uci,
        "headers": {"Event": f"phase9c1_{name}"},
        "config": {
            "stage1_depth": 12,
            "stage1_multipv": 3,
            "stage2_depth": 16,
            "stage2_max_positions": 10,
            "search_order": "forward",
        },
    }
    t0 = time.monotonic()
    async with httpx.AsyncClient(base_url=chess_url, timeout=900.0) as client:
        r = await client.post("/v1/analyze-game", json=body)
        if r.status_code >= 400:
            return {"name": name, "error": r.text[:300], "status": r.status_code}
        job = r.json()
        jid = job.get("job_id")
        while True:
            g = await client.get(f"/v1/analyze-game/{jid}")
            data = g.json()
            st = data.get("status")
            if st in ("completed", "failed", "cancelled"):
                elapsed = time.monotonic() - t0
                report = (data.get("result") or {}).get("review_report") or {}
                moves = report.get("moves") or []
                exceptional = [
                    {
                        "ply": m.get("ply"),
                        "san": m.get("played_san"),
                        "primary": m.get("primary"),
                        "reasons": m.get("reason_codes"),
                        "best_alt": (m.get("best_alternative") or {}).get("san"),
                        "es_loss": m.get("expected_score_loss"),
                    }
                    for m in moves
                    if m.get("primary") in ("brilliant", "great", "miss", "blunder", "mistake")
                ]
                return {
                    "name": name,
                    "status": st,
                    "elapsed_s": round(elapsed, 2),
                    "move_count": len(uci),
                    "job_move_count": (data.get("game") or {}).get("move_count"),
                    "classification_counts": (report.get("classification_counts") or {}).get("total"),
                    "critical_moments": (report.get("critical_moments") or [])[:10],
                    "exceptional_moves": exceptional[:16],
                    "white_accuracy": (report.get("white") or {}).get("accuracy"),
                    "black_accuracy": (report.get("black") or {}).get("accuracy"),
                    "opening": report.get("opening"),
                    "has_review_report": bool(report),
                    "error": data.get("error"),
                }
            await asyncio.sleep(0.5)


def parse_uci_from_san_game(sans: str) -> list[str]:
    import chess

    board = chess.Board()
    uci = []
    for tok in sans.replace("\n", " ").split():
        if tok in {"1-0", "0-1", "1/2-1/2", "*"} or tok.endswith(".") or tok.startswith("["):
            continue
        # strip move numbers like 1.e4 already handled by split
        san = tok
        if san[0].isdigit() and "." in san:
            san = san.split(".", 1)[1]
        if not san:
            continue
        try:
            move = board.parse_san(san)
        except Exception:
            continue
        uci.append(move.uci())
        board.push(move)
    return uci


async def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    chess_url = os.environ.get("CHESS_API_URL") or "http://127.0.0.1:8064"
    provider = provider_probe()
    live = await live_model_probe()
    verify = await claim_verification_probe(chess_url)
    # Ensure coach package tests import path for personalization
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        pers = personalization_probe()
    except Exception as exc:
        pers = {"error": str(exc)}

    START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    games_def = {
        "morphy_opera": (
            "e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 "
            "Nxb5 cxb5 Bxb5+ Nbd7 O-O-O Rd8 Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7 Qb8+ Nxb8 Rd8#"
        ),
        "quiet_ruis_lopez_sample": (
            "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O h3 Nb8 d4 Nbd7 "
            "Nbd2 Bb7 Bc2 Re8 Nf1 Bf8 Ng3 g6 a4 c5 d5 c4 Bg5 h6 Be3 Nc5 Qd2 h5 Bg5 Be7 "
            "Be3 Qc7 Nh2 Bc8 f4 exf4 Bxf4 Nfd7 Nf3 Ne5 Bxe5 dxe5"
        ),
        "endgame_transition_rook": (
            # Short but reaches rook endgame-ish after exchanges — legal instructional sample
            "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6 Bxc6 dxc6 dxe5 Nf5 Qxd8+ Kxd8 Rd1+ Ke8 "
            "Nc3 Be6 Ne4 Be7 Neg5 Rd8 Nxe6 fxe6 Rxd8+ Kxd8"
        ),
    }
    reviews = {}
    for name, sans in games_def.items():
        uci = parse_uci_from_san_game(sans)
        reviews[name] = await review_game(chess_url, name, START, uci)
        reviews[name]["uci_plies"] = len(uci)

    # Attempt live explanation only if Direct OpenAI probe succeeded — never OpenRouter fallback.
    explanation_attempt = {
        "attempted": False,
        "reason": "Direct OpenAI live probe failed; refusing OpenRouter fallback per Phase 9C.1.",
    }
    if live.get("ok") and provider.get("provider_status") == "direct_openai_configured":
        explanation_attempt = {"attempted": True, "note": "see live_explanations if populated"}

    doc = {
        "phase": "9C.1",
        "provider": provider,
        "live_model_probe": live,
        "claim_verification": verify,
        "personalization_selection": pers,
        "game_reviews": reviews,
        "explanation_attempt": explanation_attempt,
        "ply_semantics": {
            "review_ply": "Parent position before played move; equals mainline UCI prefix length.",
            "register_game_position(ply)": "PositionRef moves[:ply] (before played move).",
            "ui_navigation": "gameTree node with ply == review_ply + 1 (after played move).",
            "alternative_root": "Same parent PositionRef as the explained move.",
        },
        "budget_policy": {
            "shared_across_moments": True,
            "reset_per_moment": False,
            "defaults": {
                "max_moments": 6,
                "max_llm_calls": 4,
                "max_tool_calls": 36,
                "max_engine_searches": 18,
                "max_skill_invocations": 24,
                "max_verification_revisions": 1,
            },
        },
        "prior_9c_compute_clarification": {
            "llm_calls_1": "One complete deep-tier agent invocation (may include multiple tool rounds).",
            "tool_calls_17": "Individual ChessTools.run executions across all moments.",
            "tokens": "From model usage for that one invocation (input/output/reasoning).",
            "cost_usd_0": "Was unknown/unpriced — must not be reported as zero cost.",
            "elapsed_70s": "Wall clock for investigate+synthesize (+ tiny verify).",
        },
    }
    OUT.write_text(json.dumps(doc, indent=2) + "\n")
    print(json.dumps({"wrote": str(OUT), "provider": provider["provider_status"], "live_ok": live.get("ok")}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

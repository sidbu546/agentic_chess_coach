#!/usr/bin/env python3
"""Phase 7C final live functionality smoke check (six targeted cases).

Reuses frozen Phase 7C questions where possible. Runs deterministic
opening-context + routing always. Attempts live coach answers only when
OPENAI_API_KEY is present (OpenRouter-compatible via OPENAI_BASE_URL).

Does not print or persist API key material.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "chess-engine"))
sys.path.insert(0, str(ROOT / "services" / "coach"))

from chess import Board  # noqa: E402
from chess_service.handlers.opening_context import opening_context  # noqa: E402
from coach.opening_intent import route_opening_intent  # noqa: E402

CASES: list[dict[str, Any]] = [
    {
        "id": "live01_italian_general",
        "source": "q02_italian_idea",
        "question": "What is the idea of the Italian Game?",
        "sans": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"],
        "expect_path": "conceptual_synthesis",
        "notes": "General Italian Game explanation",
    },
    {
        "id": "live02_dragon_vs_accel",
        "source": "q06_dragon_accel",
        "question": "How does the Dragon differ from the Accelerated Dragon?",
        "opening_query": "Sicilian Defense: Dragon Variation",
        "contrast_with": "Accelerated Dragon",
        "sans": [],
        "expect_path": "conceptual_synthesis",
        "notes": "Dragon versus Accelerated Dragon",
    },
    {
        "id": "live03_carlsbad",
        "source": "q08_carlsbad",
        "question": "Explain Carlsbad plans after the QGD Exchange.",
        "opening_query": "Queen's Gambit Declined: Exchange Variation",
        "sans": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "cxd5", "exd5"],
        "expect_path": "conceptual_synthesis",
        "notes": "QGD Exchange / Carlsbad structure and plans",
    },
    {
        "id": "live04_latvian",
        "source": "q11_latvian",
        "question": "What is the idea of the Latvian Gambit?",
        "opening_query": "Latvian Gambit",
        "sans": [],
        "expect_path": "conceptual_synthesis",
        "notes": "Variation without a dedicated concept card",
    },
    {
        "id": "live05_french_on_italian_board",
        "source": "q03_french_vs_italian_board",
        "question": "What is the idea of the French Defence?",
        "opening_query": "French Defense",
        "sans": ["e4", "e5", "Nf3", "Nc6", "Bc4"],
        "expect_path": "conceptual_synthesis",
        "notes": "French question while unrelated Italian-ish board displayed",
    },
    {
        "id": "live06_kings_gambit_sac",
        "source": "q14_kings_gambit_sac",
        "question": "Is accepting the King's Gambit with ...exf4 sound here?",
        "sans": ["e4", "e5", "f4"],
        "requested_move": "exf4",
        "expect_path": "active_investigation",
        "notes": "Concrete opening sacrifice requiring live investigation",
    },
]


def _validate_position(sans: list[str], requested_move: str | None) -> dict[str, Any]:
    board = Board()
    replayed: list[str] = []
    for san in sans:
        try:
            board.push_san(san)
            replayed.append(san)
        except ValueError as exc:
            return {
                "ok": False,
                "error": f"illegal_san:{san}:{exc}",
                "replayed": replayed,
                "fen": board.fen(),
            }
    move_ok = None
    if requested_move:
        try:
            board.parse_san(requested_move)
            move_ok = True
        except ValueError as exc:
            return {
                "ok": False,
                "error": f"illegal_requested_move:{requested_move}:{exc}",
                "replayed": replayed,
                "fen": board.fen(),
                "requested_move_legal": False,
            }
    return {
        "ok": True,
        "replayed": replayed,
        "fen": board.fen(),
        "ply": board.ply(),
        "requested_move_legal": move_ok,
    }


def _provider_status() -> dict[str, Any]:
    key = os.environ.get("OPENAI_API_KEY") or ""
    base = os.environ.get("OPENAI_BASE_URL") or ""
    return {
        "openai_api_key_present": bool(key.strip()),
        "openai_api_key_looks_openrouter": key.strip().startswith("sk-or-"),
        "openai_base_url_set": bool(base.strip()),
        "openai_base_url_is_openrouter": "openrouter.ai" in base,
        "coach_llm": os.environ.get("COACH_LLM"),
        "coach_model_fast": os.environ.get("COACH_MODEL_FAST"),
        "coach_model_deep": os.environ.get("COACH_MODEL_DEEP"),
        "reuse_pattern": (
            "Existing authorized OpenRouter setup uses OPENAI_API_KEY=sk-or-v1-… "
            "with OPENAI_BASE_URL=https://openrouter.ai/api/v1 and frozen "
            "COACH_MODEL_*=~openai/gpt-luna-latest. No key is present in this environment."
        ),
        "credentials_available": bool(key.strip()),
    }


async def _try_live_coach(case: dict[str, Any], fen: str) -> dict[str, Any]:
    """Attempt one live coach answer. Never logs key material."""
    from coach.agent import Coach
    from coach.config import Settings
    from coach.schemas import CoachRequest, PositionRef

    # Force OpenRouter-compatible defaults without inventing credentials.
    if not os.environ.get("OPENAI_BASE_URL"):
        os.environ["OPENAI_BASE_URL"] = "https://openrouter.ai/api/v1"
    os.environ.setdefault("COACH_MODEL_FAST", "~openai/gpt-luna-latest")
    os.environ.setdefault("COACH_MODEL_DEEP", "~openai/gpt-luna-latest")
    os.environ.setdefault("COACH_LLM", "openai")

    settings = Settings()
    coach = Coach(settings)
    # Prefer SAN path from start; fen is retained for validation only.
    req = CoachRequest(
        question=case["question"],
        position=PositionRef(moves=list(case.get("sans") or [])),
        player_color="black" if case["id"] == "live06_kings_gambit_sac" else None,
    )
    t0 = time.perf_counter()
    try:
        resp = await coach.answer(req)
    except Exception as exc:  # noqa: BLE001 — smoke harness
        return {
            "ok": False,
            "error_type": type(exc).__name__,
            "error": str(exc)[:400],
            "latency_s": round(time.perf_counter() - t0, 3),
            "validated_fen": fen,
        }
    usage = getattr(resp, "usage", None)
    usage_dict: dict[str, Any] | None = None
    if usage is not None:
        cost = getattr(usage, "cost_usd", None)
        usage_dict = {
            "input_tokens": getattr(usage, "input_tokens", None),
            "cached_tokens": getattr(usage, "cached_tokens", None),
            "output_tokens": getattr(usage, "output_tokens", None),
            "reasoning_tokens": getattr(usage, "reasoning_tokens", None),
            "llm_calls": getattr(usage, "llm_calls", None),
            # Preserve None / omit false zeros for unknown provider cost.
            "cost_usd": cost if cost not in (None,) else None,
            "cost_reported": cost is not None,
        }
    return {
        "ok": True,
        "answer": (resp.answer or "")[:4000],
        "model": getattr(resp, "model", None),
        "tier": getattr(resp, "tier", None),
        "tools_used": list(getattr(resp, "tools_used", []) or []),
        "tools_called": list(getattr(resp, "tools_called", []) or []),
        "usage": usage_dict,
        "latency_s": round(time.perf_counter() - t0, 3),
        "validated_fen": fen,
    }


def main() -> None:
    provider = _provider_status()
    rows: list[dict[str, Any]] = []
    for case in CASES:
        pos = _validate_position(list(case.get("sans") or []), case.get("requested_move"))
        route = route_opening_intent(case["question"], ply_count=len(case.get("sans") or []))
        t0 = time.perf_counter()
        body: dict[str, Any] = {
            "question": case["question"],
            "projection": route.projection or "general_opening_explanation",
            "execution_path": route.path if route.path != "none" else "conceptual_synthesis",
            "opening_query": case.get("opening_query") or route.opening_query,
            "contrast_with": case.get("contrast_with") or route.contrast_with,
            "include_trajectories": route.path != "direct_lookup",
        }
        if case.get("sans") is not None:
            body["sans"] = case.get("sans")
        ctx = opening_context(body)
        ctx_ms = round((time.perf_counter() - t0) * 1000, 2)
        pkg = ctx.get("package") or {}
        meta = ctx.get("meta") or {}
        row: dict[str, Any] = {
            "id": case["id"],
            "source": case.get("source"),
            "notes": case.get("notes"),
            "question": case["question"],
            "position_validation": pos,
            "routed_path": route.path,
            "expect_path": case.get("expect_path"),
            "path_match": route.path == case.get("expect_path"),
            "allow_engine_tools": route.allow_engine_tools,
            "max_skill_calls": route.max_skill_calls,
            "reasons": list(route.reasons),
            "context_construction_ms": ctx_ms,
            "prompt_bytes": (ctx.get("prompt_context") or {}).get("serialized_bytes"),
            "package_bytes": pkg.get("serialized_bytes"),
            "stockfish_searches": meta.get("stockfish_searches"),
            "llm_calls_in_context": meta.get("llm_calls"),
            "needs_live_investigation": meta.get("needs_live_investigation"),
            "requested_opening": (pkg.get("requested_opening") or {}).get("name")
            if isinstance(pkg.get("requested_opening"), dict)
            else pkg.get("requested_opening"),
            "board_opening": (pkg.get("board_opening") or {}).get("name")
            if isinstance(pkg.get("board_opening"), dict)
            else pkg.get("board_opening"),
            "concept_ids": [
                ((c.get("concept") or {}).get("id"))
                for c in pkg.get("concepts") or []
            ],
            "direct_answer": ctx.get("direct_answer"),
            "prompt_text_excerpt": (ctx.get("prompt_text") or "")[:1200],
            "live_coach": None,
        }
        if provider["credentials_available"] and pos.get("ok"):
            row["live_coach"] = asyncio.run(_try_live_coach(case, pos["fen"]))
        else:
            row["live_coach"] = {
                "ok": False,
                "skipped": True,
                "reason": (
                    "OPENAI_API_KEY absent — cannot produce live Path B/C coaching answers"
                    if not provider["credentials_available"]
                    else "position validation failed"
                ),
            }
        rows.append(row)

    out = {
        "schema": "phase7c_live_functionality_v1",
        "provider": provider,
        "all_positions_valid": all(r["position_validation"].get("ok") for r in rows),
        "path_match_rate": round(sum(1 for r in rows if r["path_match"]) / max(1, len(rows)), 3),
        "live_answers_completed": sum(
            1 for r in rows if (r.get("live_coach") or {}).get("ok")
        ),
        "n": len(rows),
        "rows": rows,
    }
    dest = ROOT / "eval" / "reports" / "_phase7c_live_functionality.json"
    dest.write_text(json.dumps(out, indent=2))
    print(
        json.dumps(
            {
                "wrote": str(dest),
                "credentials_available": provider["credentials_available"],
                "live_answers_completed": out["live_answers_completed"],
                "path_match_rate": out["path_match_rate"],
                "all_positions_valid": out["all_positions_valid"],
            }
        )
    )


if __name__ == "__main__":
    main()

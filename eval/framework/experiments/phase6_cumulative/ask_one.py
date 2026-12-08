#!/usr/bin/env python3
"""Ask one case with a specific coach root. Prints one JSON object to stdout."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path


def _normalize_model(model: str | None) -> str | None:
    if not model:
        return model
    m = model.strip()
    for prefix in ("~openai/", "openai/", "~"):
        if m.startswith(prefix):
            m = m[len(prefix) :]
    # common alias → priced key
    if m in ("gpt-luna-latest", "gpt-6-luna", "gpt-luna"):
        return "gpt-6-luna"
    return m


def _cost_usd(model: str | None, usage: dict) -> float | None:
    """Eval-layer pricing (does not modify production pricing.py)."""
    prices = {
        "gpt-6-luna": (0.10, 0.01, 0.50),
        "gpt-5.6-luna": (0.20, 0.02, 1.20),
        "gpt-6-sol": (2.00, 0.20, 10.00),
        "gpt-6.1-sol": (2.00, 0.10, 10.00),
    }
    key = _normalize_model(model)
    if key not in prices:
        return None
    p_in, p_cached, p_out = prices[key]
    inp = int(usage.get("input_tokens") or 0)
    cached = int(usage.get("cached_tokens") or 0)
    out = int(usage.get("output_tokens") or 0) + int(usage.get("reasoning_tokens") or 0)
    uncached = max(0, inp - cached)
    return round((uncached * p_in + cached * p_cached + out * p_out) / 1_000_000, 6)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["C", "D"], required=True)
    ap.add_argument("--coach-root", required=True)
    ap.add_argument("--chess-url", default="http://127.0.0.1:8064")
    ap.add_argument("--case-json", required=True)
    args = ap.parse_args()

    coach_root = Path(args.coach_root).resolve()
    if not (coach_root / "coach" / "agent.py").exists():
        raise SystemExit(f"missing coach at {coach_root}")
    sys.path.insert(0, str(coach_root))

    os.environ["COACH_LLM"] = "openai"
    os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    os.environ.setdefault("COACH_MODEL_FAST", "~openai/gpt-luna-latest")
    os.environ.setdefault("COACH_MODEL_DEEP", "~openai/gpt-luna-latest")
    os.environ["CHESS_API_URL"] = args.chess_url.rstrip("/")

    if args.system == "D":
        os.environ["COACH_KNOWLEDGE"] = "1"
        os.environ["COACH_THREAT_ANALYSIS"] = "1"
        os.environ["COACH_TACTICAL_MECHANISM"] = "1"
        os.environ["COACH_STRATEGIC_REASONING"] = "1"
    else:
        # System C tree has no such toggles; ensure we don't accidentally enable if code were mixed
        for k in (
            "COACH_KNOWLEDGE",
            "COACH_THREAT_ANALYSIS",
            "COACH_TACTICAL_MECHANISM",
            "COACH_STRATEGIC_REASONING",
        ):
            os.environ.pop(k, None)

    case = json.loads(Path(args.case_json).read_text())

    from coach.agent import CoachAgent
    from coach.app import make_llm
    from coach.chess_client import ChessClient
    from coach.config import Settings
    from coach.memory import PlayerMemory
    from coach.schemas import CoachRequest, PositionRef
    from coach import tools as coach_tools

    # Settings reads feature toggles from env at construction (frozen dataclass).
    settings = Settings(chess_api_url=args.chess_url.rstrip("/"))

    tool_names = {t["name"] for t in coach_tools.TOOL_DEFINITIONS}
    if args.system == "C" and "review_move" not in tool_names:
        raise SystemExit("System C missing review_move")
    if args.system == "D":
        for req in ("review_move", "analyze_threats", "analyze_tactics", "analyze_strategy"):
            if req not in tool_names:
                raise SystemExit(f"System D missing {req}")

    client = ChessClient(args.chess_url.rstrip("/"), timeout=180.0)
    llm = make_llm(settings)
    memory = PlayerMemory(":memory:")
    agent = CoachAgent(settings, client, llm, memory=memory)

    pos = case["position"]
    req = CoachRequest(
        question=case["question"],
        position=PositionRef(start_fen=pos.get("start_fen"), moves=list(pos.get("moves") or [])),
        player_id=f"p_cd_{args.system}_{case['id']}",
        player_color=case.get("player_color"),
        depth="deep",
    )
    memory.update(
        req.player_id,
        {"level": case.get("level") or "intermediate", "explanation_depth": "deep"},
    )

    t0 = time.perf_counter()
    err = None
    resp = None
    try:
        resp = await asyncio.wait_for(agent.ask(req), timeout=240)
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    latency_s = round(time.perf_counter() - t0, 3)

    prompts = coach_root / "coach" / "prompts.py"
    tools = coach_root / "coach" / "tools.py"
    out = {
        "id": case["id"],
        "system": args.system,
        "category": case.get("category"),
        "control": case.get("control"),
        "level": case.get("level"),
        "question": case["question"],
        "position": case["position"],
        "latency_s": latency_s,
        "error": err,
        "coach_root": str(coach_root),
        "prompts_sha256": hashlib.sha256(prompts.read_bytes()).hexdigest() if prompts.exists() else None,
        "tools_sha256": hashlib.sha256(tools.read_bytes()).hexdigest() if tools.exists() else None,
        "tool_schema_names": sorted(tool_names),
    }
    if resp is not None:
        usage = {}
        if resp.usage is not None:
            usage = resp.usage.model_dump() if hasattr(resp.usage, "model_dump") else asdict(resp.usage)
        raw_cost = usage.get("cost_usd")
        repaired = _cost_usd(getattr(resp, "model", None) or os.environ.get("COACH_MODEL_DEEP"), usage)
        out.update(
            {
                "answer": resp.answer,
                "tier": resp.tier,
                "model": resp.model,
                "tools_called": list(resp.tools_called or []),
                "tools_used": list(resp.tools_used or []),
                "claims": [
                    {
                        "text": c.text,
                        "checked": c.checked,
                        "verdict": (c.result or {}).get("verdict"),
                    }
                    for c in (resp.claims or [])
                ],
                "lines": [
                    {"title": ln.title, "sans": [s.san for s in ln.steps]}
                    for ln in (resp.lines or [])
                ],
                "usage": usage,
                "cost_usd_raw": raw_cost,
                "cost_usd_repaired": repaired,
                "cost_metering_note": (
                    "raw production cost_usd may be 0.0 for ~openai/ alias; "
                    "cost_usd_repaired prices via eval-layer normalization to gpt-6-luna"
                ),
            }
        )
        # Optional investigation snapshot if present on response meta
        meta = getattr(resp, "meta", None) or {}
        if isinstance(meta, dict) and meta:
            out["meta"] = meta

    await client.aclose()
    print(json.dumps(out))


if __name__ == "__main__":
    asyncio.run(main())

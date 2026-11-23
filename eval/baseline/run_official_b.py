#!/usr/bin/env python3
"""Official System B baseline runner (Phase 3B).

Runs the *unmodified* teammate coach against the Phase 2 chess service with a
real OpenAI-compatible model. Refuses scripted LLM.

Example:

  export OPENAI_API_KEY=...
  export COACH_ROOT=/tmp/think64-ui/services/coach
  export CHESS_API_URL=http://127.0.0.1:8064
  services/chess-engine/.venv/bin/python eval/baseline/run_official_b.py --split dev

Traces land in eval/baseline/system_b/raw/<split>/<id>.json
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
DATASET = EVAL / "dataset" / "cases.jsonl"
SPLIT = EVAL / "dataset" / "split.json"
OUT_ROOT = EVAL / "baseline" / "system_b"


def _die(msg: str, code: int = 2) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_cases(split: str) -> list[dict[str, Any]]:
    ids = set(json.loads(SPLIT.read_text())[split])
    cases = [json.loads(line) for line in DATASET.read_text().splitlines()]
    return [c for c in cases if c["id"] in ids]


def ensure_coach_path(coach_root: Path) -> None:
    if not (coach_root / "coach" / "agent.py").exists():
        _die(
            f"Coach package not found at {coach_root}. "
            "Set COACH_ROOT to the teammate services/coach directory "
            "(e.g. a worktree of origin/siddhanth/person2-webapp-coach-llm-memory-eval)."
        )
    # Insert the parent of the `coach` package (i.e. services/coach).
    sys.path.insert(0, str(coach_root.resolve()))


class InstrumentedChess:
    """Wrap ChessClient to record engine / verify traffic without changing coach code."""

    def __init__(self, inner: Any):
        self._inner = inner
        self.events: list[dict[str, Any]] = []

    async def aclose(self) -> None:
        await self._inner.aclose()

    async def health(self) -> dict[str, Any]:
        return await self._inner.health()

    async def position(self, position: dict[str, Any], pieces: bool = False) -> dict[str, Any]:
        return await self._timed("position", self._inner.position(position, pieces=pieces))

    async def move(self, position: dict[str, Any], move: str, notation: str = "uci") -> dict[str, Any]:
        return await self._timed("move", self._inner.move(position, move, notation))

    async def analyze(self, position: dict[str, Any], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._timed("analyze", self._inner.analyze(position, limits), extra={"limits": limits})

    async def compare(self, position: dict[str, Any], moves: list[str], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._timed(
            "compare", self._inner.compare(position, moves, limits), extra={"limits": limits, "n_moves": len(moves)}
        )

    async def verify(self, position: dict[str, Any], claims: list[dict[str, Any]], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._timed("verify", self._inner.verify(position, claims, limits), extra={"n_claims": len(claims)})

    async def to_uci(self, position: dict[str, Any], san: str) -> tuple[str | None, str | None]:
        return await self._inner.to_uci(position, san)

    async def _timed(self, kind: str, coro: Any, extra: dict[str, Any] | None = None) -> Any:
        t0 = time.perf_counter()
        err = None
        data = None
        try:
            data = await coro
            return data
        except Exception as exc:  # noqa: BLE001 — record then re-raise
            err = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            ms = (time.perf_counter() - t0) * 1000
            row: dict[str, Any] = {"kind": kind, "ms": round(ms, 2)}
            if extra:
                row.update(extra)
            if err:
                row["error"] = err
            elif isinstance(data, dict) and kind == "analyze":
                a = data.get("analysis") or {}
                row["engine"] = a.get("engine")
                row["depth"] = a.get("depth")
                row["nodes"] = a.get("nodes")
                row["engine_time_ms"] = a.get("time_ms")
                cands = a.get("candidates") or []
                if cands:
                    row["best_uci"] = (cands[0].get("move") or {}).get("uci")
            self.events.append(row)


def config_record(args: argparse.Namespace, coach_root: Path, health: dict[str, Any]) -> dict[str, Any]:
    prompts = coach_root / "coach" / "prompts.py"
    prompts_sha = hashlib.sha256(prompts.read_bytes()).hexdigest() if prompts.exists() else None
    # Prefer git SHA of coach worktree if available.
    coach_commit = os.environ.get("COACH_COMMIT")
    if not coach_commit:
        git_dir = coach_root.parents[1] / ".git"
        head = coach_root.parents[1] / ".git"
        # worktree may be detached; try `git rev-parse` via reading HEAD file is fragile — use env/shell later.
        coach_commit = None
    return {
        "system": "B",
        "phase": "3B",
        "dataset_version": json.loads((EVAL / "dataset" / "MANIFEST.json").read_text())["version"],
        "split": args.split,
        "provider": "openai",
        "model_fast": os.environ.get("COACH_MODEL_FAST", "~openai/gpt-luna-latest"),
        "model_deep": os.environ.get("COACH_MODEL_DEEP", "~openai/gpt-luna-latest"),
        "effort_fast": os.environ.get("COACH_EFFORT_FAST", "low"),
        "effort_deep": os.environ.get("COACH_EFFORT_DEEP", "high"),
        "openai_base_url": os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
        "max_tool_rounds": 6,
        "max_revisions": 1,
        "prompts_sha256": prompts_sha,
        "coach_root": str(coach_root.resolve()),
        "coach_commit": coach_commit or _git_sha(coach_root.parents[1]),
        "chess_api_url": args.chess_url,
        "chess_engine_commit": _git_sha(ROOT),
        "stockfish": (health.get("engine") or {}),
        "provisional_N_nodes": 150_000,
        "epsilon_expected": 0.015,
        "note": "System B uses existing coach depth limits (not N). N=150k is for later review_move ops checks.",
    }


def _git_sha(repo: Path) -> str | None:
    head = repo / ".git"
    try:
        import subprocess

        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    except Exception:  # noqa: BLE001
        if head.is_file():
            # worktree pointer
            return None
        return None


async def run_one(agent: Any, memory: Any, chess_wrap: InstrumentedChess, case: dict[str, Any]) -> dict[str, Any]:
    from coach.schemas import CoachRequest, PositionRef  # type: ignore

    chess_wrap.events = []
    pid = f"p_eval-{case['id']}"
    memory.forget(pid)
    memory.update(
        pid,
        {"level": case.get("level") or "intermediate", "explanation_depth": case.get("depth") or "normal"},
    )
    pos = case["position"]
    req = CoachRequest(
        question=case["question"],
        position=PositionRef(**{k: v for k, v in pos.items() if v is not None}),
        last_move=case.get("last_move"),
        player_id=pid,
        player_color=case.get("player_color"),
        depth=case.get("tier") or "auto",
    )
    t0 = time.perf_counter()
    err = None
    resp = None
    try:
        resp = await agent.ask(req)
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    total_ms = (time.perf_counter() - t0) * 1000

    engine_events = [e for e in chess_wrap.events if e["kind"] in ("analyze", "compare")]
    engine_ms = sum(e["ms"] for e in engine_events)
    out: dict[str, Any] = {
        "id": case["id"],
        "stratum": case["stratum"],
        "split": case.get("split"),
        "question": case["question"],
        "position": case["position"],
        "ground_truth": case.get("ground_truth"),
        "level": case.get("level"),
        "total_ms": round(total_ms, 1),
        "engine_events": chess_wrap.events,
        "engine_search_count": len(engine_events),
        "engine_wall_ms": round(engine_ms, 1),
        "error": err,
    }
    if resp is not None:
        out.update(
            {
                "answer": resp.answer,
                "tier": resp.tier,
                "model": resp.model,
                "tools_called": list(resp.tools_called),
                "tools_used": list(resp.tools_used),
                "claims": [
                    {"text": c.text, "checked": c.checked, "verdict": (c.result or {}).get("verdict"), "result": c.result}
                    for c in resp.claims
                ],
                "lines": [
                    {"title": ln.title, "sans": [s.san for s in ln.steps], "ucis": [s.uci for s in ln.steps]}
                    for ln in resp.lines
                ],
                "usage": resp.usage.model_dump() if hasattr(resp.usage, "model_dump") else asdict(resp.usage),
                "fallback": resp.tier == "fallback",
            }
        )
        # Approximate model wait as total - engine wall (includes verify/position/move too).
        other_ms = sum(e["ms"] for e in chess_wrap.events)
        out["chess_api_wall_ms"] = round(other_ms, 1)
        out["approx_model_ms"] = round(max(0.0, total_ms - other_ms), 1)
    return out


async def amain(args: argparse.Namespace) -> None:
    if not os.environ.get("OPENAI_API_KEY"):
        _die(
            "OPENAI_API_KEY is not set. Official System B requires the real model. "
            "Do not use COACH_LLM=scripted for this run."
        )
    os.environ["COACH_LLM"] = "openai"  # hard-require real model
    coach_root = Path(args.coach_root)
    ensure_coach_path(coach_root)

    from coach.agent import CoachAgent  # type: ignore
    from coach.app import make_llm  # type: ignore
    from coach.chess_client import ChessClient  # type: ignore
    from coach.config import Settings  # type: ignore
    from coach.memory import PlayerMemory  # type: ignore

    settings = Settings()
    if settings.resolved_llm() != "openai":
        _die(f"resolved LLM is {settings.resolved_llm()!r}; expected openai")

    raw_chess = ChessClient(args.chess_url, timeout=120.0)
    chess = InstrumentedChess(raw_chess)
    try:
        health = await chess.health()
    except Exception as exc:  # noqa: BLE001
        await raw_chess.aclose()
        _die(f"chess service health failed at {args.chess_url}: {exc}")

    cfg = config_record(args, coach_root, health)
    out_dir = OUT_ROOT / "raw" / args.split
    out_dir.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / f"config_{args.split}.json").write_text(json.dumps(cfg, indent=2) + "\n")
    print(json.dumps(cfg, indent=2), flush=True)

    memory = PlayerMemory(":memory:")
    llm = make_llm(settings)
    if getattr(llm, "name", "") == "scripted":
        await raw_chess.aclose()
        memory.close()
        _die("make_llm returned scripted — refusing")
    agent = CoachAgent(settings, chess, llm, memory)

    cases = load_cases(args.split)
    if args.only:
        want = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in want]
    if args.limit:
        cases = cases[: args.limit]
    print(f"running {len(cases)} cases split={args.split}", flush=True)

    results: list[dict[str, Any]] = []
    sem = asyncio.Semaphore(args.parallel)

    async def one(case: dict[str, Any]) -> dict[str, Any]:
        async with sem:
            # Fresh event buffer per case via shared wrap; serialize if parallel>1 by semaphore=1 recommended.
            row = await run_one(agent, memory, chess, case)
            path = out_dir / f"{case['id']}.json"
            path.write_text(json.dumps(row, indent=2) + "\n")
            status = row.get("error") or f"tier={row.get('tier')} tools={row.get('tools_called')}"
            print(f"  {case['id']:<24} {status}  {row['total_ms']:.0f}ms", flush=True)
            return row

    try:
        # Keep parallel=1 by default so engine event attribution stays correct.
        for case in cases:
            results.append(await one(case))
    finally:
        await raw_chess.aclose()
        memory.close()

    index = {
        "config": cfg,
        "n": len(results),
        "errors": sum(1 for r in results if r.get("error")),
        "fallbacks": sum(1 for r in results if r.get("fallback")),
        "ids": [r["id"] for r in results],
    }
    (OUT_ROOT / f"index_{args.split}.json").write_text(json.dumps(index, indent=2) + "\n")
    print(json.dumps(index, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--chess-url", default=os.environ.get("CHESS_API_URL", "http://127.0.0.1:8064"))
    ap.add_argument(
        "--coach-root",
        default=os.environ.get("COACH_ROOT", "/tmp/think64-ui/services/coach"),
        help="Path to services/coach containing the coach package",
    )
    ap.add_argument("--only", default=None, help="Comma-separated case ids")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--parallel", type=int, default=1, help="Keep 1 so engine traces stay attributable")
    args = ap.parse_args()
    if args.parallel != 1:
        print("WARNING: parallel!=1 may interleave engine event attribution", file=sys.stderr)
    asyncio.run(amain(args))


if __name__ == "__main__":
    main()

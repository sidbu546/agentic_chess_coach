#!/usr/bin/env python3
"""Official v1 interleaved FINAL_TEST runner — Systems A, B, C.

Preserves known B/C architectures (B = clean coach @ 50bc438; C = Phase 5 patch).
Does not modify agent code.

  export OPENAI_API_KEY=...
  export OPENAI_BASE_URL=https://openrouter.ai/api/v1
  services/chess-engine/.venv/bin/python \\
    eval/framework/experiments/official_v1/run_final_test_abc.py [--smoke] [--limit N] [--only id]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
EVAL = ROOT / "eval"
FT = EVAL / "dataset" / "final_test_v1"
OUT = EVAL / "framework" / "experiments" / "official_v1"
RAW = OUT / "raw"
PINS = OUT / "pins_launch.json"

MODEL = "~openai/gpt-luna-latest"
EFFORT_A = "high"
VANILLA_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
}


def _die(msg: str, code: int = 2) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def load_cases() -> list[dict[str, Any]]:
    cases = [json.loads(l) for l in (FT / "cases.jsonl").read_text().splitlines() if l.strip()]
    index = json.loads((FT / "index.json").read_text())
    assert len(cases) == index["n"] == 60
    ids = {c["id"] for c in cases}
    assert ids == set(index["case_ids"])
    return sorted(cases, key=lambda c: (c["stratum"], c["id"]))


def verify_integrity(cases: list[dict[str, Any]]) -> dict[str, Any]:
    from collections import Counter

    by = Counter(c["stratum"] for c in cases)
    problems = []
    if dict(by) != {"S1": 15, "S2": 15, "S3": 15, "S4": 15}:
        problems.append(f"stratum counts {dict(by)}")
    if len({c["id"] for c in cases}) != 60:
        problems.append("duplicate ids")
    for c in cases:
        if (c.get("role") or "").upper() != "FINAL_TEST":
            problems.append(f"bad role {c['id']}")
            break
        if not c.get("question") or not c.get("position"):
            problems.append(f"missing fields {c['id']}")
            break
    report = {
        "ok": not problems,
        "n": len(cases),
        "by_stratum": dict(by),
        "problems": problems,
        "dataset_version": "final_test_v1.0",
    }
    (OUT / "dataset_integrity.json").write_text(json.dumps(report, indent=2) + "\n")
    if problems:
        _die(f"dataset integrity failed: {problems}")
    return report


def fen_brief(position: dict[str, Any]) -> str:
    try:
        import chess

        board = chess.Board(position.get("start_fen") or chess.STARTING_FEN)
        for u in position.get("moves") or []:
            board.push_uci(u)
        fen = board.fen()
        stm = "White" if board.turn else "Black"
        return f"FEN: {fen}\nSide to move: {stm}"
    except Exception as exc:  # noqa: BLE001
        return f"position={position!r} (fen error: {exc})"


VANILLA_SYSTEM = """You are a chess coach. Answer the player's question using your own chess knowledge.
There are no external engines or tools available. Be accurate when you can; if unsure, say so.
Write moves in SAN. Plain prose — no headings or bullet lists unless listing moves.
Pitch the explanation to the stated player level.
{level_guide}
Keep answers concise: typically 2–5 sentences, up to about 200 words for a complex question.
Return JSON with a single field `answer` (string)."""


LEVEL_GUIDE = {
    "beginner": (
        "The player is a beginner (roughly under 1200). Use plain words, name pieces and squares, "
        "explain one idea at a time."
    ),
    "intermediate": (
        "The player is an intermediate club player (roughly 1200-1800). Use standard chess terms "
        "and connect the move to a plan or principle."
    ),
    "advanced": (
        "The player is advanced (roughly 1800+). Be concise and concrete: lines in SAN and the "
        "precise reason one move beats another."
    ),
}


async def run_system_a(case: dict[str, Any]) -> dict[str, Any]:
    from openai import AsyncOpenAI

    try:
        from coach.pricing import cost_usd  # type: ignore
        from coach.llm.base import LLMUsage  # type: ignore
    except Exception:  # noqa: BLE001
        cost_usd = None
        LLMUsage = None

    level = case.get("level") or "intermediate"
    system = VANILLA_SYSTEM.format(level_guide=LEVEL_GUIDE.get(level, LEVEL_GUIDE["intermediate"]))
    user = (
        f"Player level: {level}\n"
        f"{fen_brief(case['position'])}\n"
        f"Question: {case['question']}"
    )
    client = AsyncOpenAI()
    t0 = time.perf_counter()
    err = None
    answer = None
    model = MODEL
    usage_out: dict[str, Any] = {}
    model_resolved = None
    try:
        resp = await client.responses.create(
            model=MODEL,
            instructions=system,
            input=[{"role": "user", "content": user}],
            tools=[],
            reasoning={"effort": EFFORT_A},
            text={
                "format": {
                    "type": "json_schema",
                    "name": "vanilla_answer",
                    "strict": True,
                    "schema": VANILLA_SCHEMA,
                }
            },
            store=False,
            include=["reasoning.encrypted_content"],
        )
        raw = json.loads(resp.output_text)
        answer = raw.get("answer")
        model = getattr(resp, "model", None) or MODEL
        model_resolved = model if model != MODEL else None
        u = getattr(resp, "usage", None)
        if u is not None:
            in_details = getattr(u, "input_tokens_details", None)
            out_details = getattr(u, "output_tokens_details", None)
            usage_out = {
                "input_tokens": u.input_tokens or 0,
                "cached_tokens": (getattr(in_details, "cached_tokens", 0) or 0) if in_details else 0,
                "output_tokens": u.output_tokens or 0,
                "reasoning_tokens": (getattr(out_details, "reasoning_tokens", 0) or 0) if out_details else 0,
                "calls": 1,
            }
            if cost_usd and LLMUsage:
                usage_out["cost_usd"] = cost_usd(
                    MODEL,
                    LLMUsage(
                        input_tokens=usage_out["input_tokens"],
                        cached_tokens=usage_out["cached_tokens"],
                        output_tokens=usage_out["output_tokens"],
                        reasoning_tokens=usage_out["reasoning_tokens"],
                        calls=1,
                    ),
                )
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    total_ms = (time.perf_counter() - t0) * 1000
    out: dict[str, Any] = {
        "id": case["id"],
        "system": "A",
        "stratum": case["stratum"],
        "role": "FINAL_TEST",
        "question": case["question"],
        "position": case["position"],
        "ground_truth": case.get("ground_truth"),
        "level": level,
        "total_ms": round(total_ms, 1),
        "engine_events": [],
        "engine_search_count": 0,
        "engine_wall_ms": 0.0,
        "tools_called": [],
        "tools_used": [],
        "claims": [],
        "lines": [],
        "review_move_calls": 0,
        "fallback": False,
        "model": model,
        "model_resolved": model_resolved,
        "tier": "vanilla",
        "usage": usage_out,
        "error": err,
        "answer": answer,
        "feature_flags": {
            "chess_rules": False,
            "stockfish": False,
            "coach_tools": False,
            "review_move": False,
            "verifier": False,
        },
    }
    return out


class InstrumentedChess:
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

    async def review_move(self, position: dict[str, Any], move: str) -> dict[str, Any]:
        return await self._timed(
            "review-move",
            self._inner.review_move(position, move),
            extra={"move": move},
            capture_review=True,
        )

    async def verify(self, position: dict[str, Any], claims: list[dict[str, Any]], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._timed("verify", self._inner.verify(position, claims, limits), extra={"n_claims": len(claims)})

    async def to_uci(self, position: dict[str, Any], san: str) -> tuple[str | None, str | None]:
        return await self._inner.to_uci(position, san)

    async def _timed(
        self,
        kind: str,
        coro: Any,
        extra: dict[str, Any] | None = None,
        *,
        capture_review: bool = False,
    ) -> Any:
        t0 = time.perf_counter()
        err = None
        data = None
        try:
            data = await coro
            return data
        except Exception as exc:  # noqa: BLE001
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
            elif isinstance(data, dict) and capture_review:
                row["verdict"] = data.get("verdict")
                row["explanation_mode"] = (data.get("explanation") or {}).get("mode")
                row["forcedness"] = data.get("forcedness")
                anc = (data.get("explanation") or {}).get("anchor")
                row["anchor_kind"] = None if not anc else anc.get("kind")
                row["n_searches"] = len(data.get("searches") or [])
                row["expected_delta"] = (data.get("gap") or {}).get("expected_delta")
            self.events.append(row)


def coerce_last_move(case: dict[str, Any]) -> dict[str, str] | None:
    """CoachRequest.last_move expects Move{uci,san}; FINAL_TEST may store bare UCI."""
    raw = case.get("last_move")
    if raw is None:
        return None
    if isinstance(raw, dict) and raw.get("uci") and raw.get("san"):
        return {"uci": str(raw["uci"]), "san": str(raw["san"])}
    uci = raw if isinstance(raw, str) else (raw.get("uci") if isinstance(raw, dict) else None)
    if not uci:
        return None
    try:
        import chess

        pos = case.get("position") or {}
        board = chess.Board(pos.get("start_fen") or chess.STARTING_FEN)
        for u in pos.get("moves") or []:
            if u == uci:
                return {"uci": uci, "san": board.san(chess.Move.from_uci(uci))}
            board.push_uci(str(u))
        return {"uci": uci, "san": board.san(chess.Move.from_uci(uci))}
    except Exception:  # noqa: BLE001
        return None


async def run_one_bc(
    system: str,
    agent: Any,
    memory: Any,
    chess_wrap: InstrumentedChess,
    case: dict[str, Any],
) -> dict[str, Any]:
    from coach.schemas import CoachRequest, PositionRef  # type: ignore

    chess_wrap.events = []
    pid = f"p_eval-{system}-{case['id']}"
    memory.forget(pid)
    memory.update(
        pid,
        {"level": case.get("level") or "intermediate", "explanation_depth": case.get("depth") or "normal"},
    )
    pos = case["position"]
    req = CoachRequest(
        question=case["question"],
        position=PositionRef(**{k: v for k, v in pos.items() if v is not None}),
        last_move=coerce_last_move(case),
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
    engine_events = [e for e in chess_wrap.events if e["kind"] in ("analyze", "compare", "review-move")]
    review_events = [e for e in chess_wrap.events if e["kind"] == "review-move"]
    engine_ms = sum(e["ms"] for e in engine_events)
    out: dict[str, Any] = {
        "id": case["id"],
        "system": system,
        "stratum": case["stratum"],
        "role": "FINAL_TEST",
        "question": case["question"],
        "position": case["position"],
        "ground_truth": case.get("ground_truth"),
        "level": case.get("level"),
        "total_ms": round(total_ms, 1),
        "engine_events": chess_wrap.events,
        "engine_search_count": len(engine_events),
        "engine_wall_ms": round(engine_ms, 1),
        "review_move_calls": len(review_events),
        "review_move_events": review_events,
        "error": err,
        "feature_flags": {
            "chess_rules": True,
            "stockfish": True,
            "coach_tools": True,
            "review_move": system == "C",
            "verifier": True,
            "explanation_licenses": system == "C",
        },
    }
    if resp is not None:
        model = resp.model
        out.update(
            {
                "answer": resp.answer,
                "tier": resp.tier,
                "model": model,
                "model_resolved": model if model and model != MODEL else None,
                "tools_called": list(resp.tools_called),
                "tools_used": list(resp.tools_used),
                "claims": [
                    {
                        "text": c.text,
                        "checked": c.checked,
                        "verdict": (c.result or {}).get("verdict"),
                        "result": c.result,
                    }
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
        other_ms = sum(e["ms"] for e in chess_wrap.events)
        out["chess_api_wall_ms"] = round(other_ms, 1)
        out["approx_model_ms"] = round(max(0.0, total_ms - other_ms), 1)
    return out


def _purge_coach_modules() -> None:
    for k in list(sys.modules):
        if k == "coach" or k.startswith("coach."):
            del sys.modules[k]


def setup_bc_agent(system: str, coach_root: Path, chess_url: str):
    _purge_coach_modules()
    # Prefer this coach root
    while str(coach_root.resolve()) in sys.path:
        sys.path.remove(str(coach_root.resolve()))
    sys.path.insert(0, str(coach_root.resolve()))

    from coach.agent import CoachAgent  # type: ignore
    from coach.app import make_llm  # type: ignore
    from coach.chess_client import ChessClient  # type: ignore
    from coach.config import Settings  # type: ignore
    from coach.memory import PlayerMemory  # type: ignore
    from coach import tools as coach_tools  # type: ignore

    names = {t["name"] for t in coach_tools.TOOL_DEFINITIONS}
    if system == "C" and "review_move" not in names:
        _die("System C coach missing review_move")
    if system == "B" and "review_move" in names:
        _die("System B coach unexpectedly exposes review_move")

    settings = Settings()
    if settings.resolved_llm() != "openai":
        _die(f"resolved LLM is {settings.resolved_llm()!r}; expected openai")
    raw_chess = ChessClient(chess_url, timeout=180.0)
    chess = InstrumentedChess(raw_chess)
    memory = PlayerMemory(":memory:")
    llm = make_llm(settings)
    if getattr(llm, "name", "") == "scripted":
        _die("make_llm returned scripted — refusing")
    agent = CoachAgent(settings, chess, llm, memory)
    return agent, memory, chess, raw_chess


async def worker_loop(system: str, coach_root: Path, chess_url: str) -> None:
    """Long-lived stdin JSONL worker for B or C."""
    agent, memory, chess, raw_chess = setup_bc_agent(system, coach_root, chess_url)
    try:
        health = await chess.health()
        print(json.dumps({"worker_ready": system, "health": health}), flush=True)
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            msg = json.loads(line)
            if msg.get("cmd") == "quit":
                break
            case = msg["case"]
            row = await run_one_bc(system, agent, memory, chess, case)
            print(json.dumps({"result": row}), flush=True)
    finally:
        await raw_chess.aclose()
        memory.close()


def coach_python() -> str:
    """Prefer the Think64 coach venv (httpx/openai), then COACH_PY, then current interpreter."""
    candidates = [
        os.environ.get("COACH_PY"),
        "/tmp/think64-ui/.venv/bin/python",
        sys.executable,
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return sys.executable


def start_worker(system: str, coach_root: Path, chess_url: str, env: dict[str, str]) -> subprocess.Popen:
    script = Path(__file__).resolve()
    py = coach_python()
    cmd = [
        py,
        str(script),
        "--worker",
        system,
        "--coach-root",
        str(coach_root),
        "--chess-url",
        chess_url,
    ]
    return subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        bufsize=1,
    )


def worker_ask(proc: subprocess.Popen, case: dict[str, Any], timeout: float = 900.0) -> dict[str, Any]:
    """Ask a B/C worker. Uses select() so a hung LLM call cannot block forever."""
    import select

    assert proc.stdin and proc.stdout
    proc.stdin.write(json.dumps({"case": case}) + "\n")
    proc.stdin.flush()
    deadline = time.time() + timeout
    buf = ""
    fd = proc.stdout.fileno()
    while time.time() < deadline:
        remaining = max(0.1, deadline - time.time())
        ready, _, _ = select.select([fd], [], [], min(30.0, remaining))
        if not ready:
            if proc.poll() is not None:
                err = proc.stderr.read() if proc.stderr else ""
                raise RuntimeError(f"worker died: {err[-2000:]}")
            continue
        chunk = proc.stdout.readline()
        if not chunk:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"worker died: {err[-2000:]}")
        buf += chunk
        if not chunk.endswith("\n"):
            continue
        line = buf
        buf = ""
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "result" in msg:
            return msg["result"]
        # ignore ready/noise
    raise TimeoutError(f"worker timed out after {timeout:.0f}s on {case.get('id')}")


def write_row(system: str, row: dict[str, Any]) -> Path:
    d = RAW / system.lower()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{row['id']}.json"
    path.write_text(json.dumps(row, indent=2) + "\n")
    return path


def already_done(system: str, case_id: str) -> bool:
    p = RAW / system.lower() / f"{case_id}.json"
    if not p.exists():
        return False
    try:
        row = json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return False
    return bool(row.get("answer")) and not row.get("error")


async def amain(args: argparse.Namespace) -> None:
    if args.worker:
        if not os.environ.get("OPENAI_API_KEY"):
            _die("OPENAI_API_KEY missing in worker")
        os.environ["COACH_LLM"] = "openai"
        os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
        os.environ.setdefault("COACH_MODEL_FAST", MODEL)
        os.environ.setdefault("COACH_MODEL_DEEP", MODEL)
        await worker_loop(args.worker, Path(args.coach_root), args.chess_url)
        return

    if not os.environ.get("OPENAI_API_KEY"):
        _die("OPENAI_API_KEY is not set")
    os.environ["COACH_LLM"] = "openai"
    os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    os.environ.setdefault("COACH_MODEL_FAST", MODEL)
    os.environ.setdefault("COACH_MODEL_DEEP", MODEL)

    if not PINS.exists():
        _die(f"missing pins {PINS}")
    pins = json.loads(PINS.read_text())
    coach_b = Path(pins["coach_b"]["root"])
    coach_c = Path(pins["coach_c"]["root"])
    if not (coach_b / "coach" / "agent.py").exists():
        _die(f"coach B missing at {coach_b}")
    if not (coach_c / "coach" / "agent.py").exists():
        _die(f"coach C missing at {coach_c}")

    cases = load_cases()
    integrity = verify_integrity(cases)
    print("integrity", json.dumps(integrity), flush=True)

    if args.smoke:
        sel = json.loads((FT / "human_subset_selection.json").read_text())
        smoke_ids = [sel["human_eval_subset_24_by_stratum"][s][0] for s in ("S1", "S2", "S3", "S4")]
        cases = [c for c in cases if c["id"] in set(smoke_ids)]
        print(f"SMOKE cases: {[c['id'] for c in cases]}", flush=True)

    if args.only:
        want = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in want]
    if args.limit:
        cases = cases[: args.limit]

    # Put coach-b on path for System A pricing import convenience
    sys.path.insert(0, str(coach_b.resolve()))

    env = os.environ.copy()
    env["COACH_LLM"] = "openai"
    env.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    env.setdefault("COACH_MODEL_FAST", MODEL)
    env.setdefault("COACH_MODEL_DEEP", MODEL)

    print("starting B/C workers…", flush=True)
    proc_b = start_worker("B", coach_b, args.chess_url, env)
    proc_c = start_worker("C", coach_c, args.chess_url, env)

    def await_ready(proc: subprocess.Popen, label: str) -> None:
        assert proc.stdout
        deadline = time.time() + 120
        while time.time() < deadline:
            line = proc.stdout.readline()
            if not line:
                err = proc.stderr.read() if proc.stderr else ""
                _die(f"worker {label} failed to start: {err[-2000:]}")
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            if msg.get("worker_ready") == label:
                print(f"worker {label} ready", msg.get("health"), flush=True)
                return
        _die(f"worker {label} ready timeout")

    try:
        await_ready(proc_b, "B")
        await_ready(proc_c, "C")

        run_manifest = {
            "schema_version": "run_manifest_v1.0",
            "run_id": f"official_v1_final_test_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            "dataset_version": "final_test_v1.0",
            "dataset_role": "FINAL_TEST",
            "protocol_version": "1.0",
            "systems": ["A", "B", "C"],
            "execution_order": "per_case_A_then_B_then_C",
            "case_ids": [c["id"] for c in cases],
            "pins": pins,
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "smoke": bool(args.smoke),
            "learning_eligible_outputs": False,
        }
        (OUT / "run_manifest.json").write_text(json.dumps(run_manifest, indent=2) + "\n")

        n = len(cases)
        for i, case in enumerate(cases, 1):
            cid = case["id"]
            print(f"\n=== [{i}/{n}] {cid} ({case['stratum']}) ===", flush=True)
            for system, runner in (
                ("A", None),
                ("B", proc_b),
                ("C", proc_c),
            ):
                if args.skip_existing and already_done(system, cid):
                    print(f"  {system}: skip existing", flush=True)
                    continue
                t0 = time.perf_counter()
                try:
                    if system == "A":
                        row = await run_system_a(case)
                    else:
                        row = worker_ask(runner, case)  # type: ignore[arg-type]
                except (TimeoutError, RuntimeError) as exc:
                    # Record failure and continue; resume via --skip-existing.
                    row = {
                        "id": cid,
                        "system": system,
                        "stratum": case["stratum"],
                        "role": "FINAL_TEST",
                        "question": case["question"],
                        "position": case["position"],
                        "ground_truth": case.get("ground_truth"),
                        "level": case.get("level"),
                        "total_ms": round((time.perf_counter() - t0) * 1000, 1),
                        "answer": None,
                        "error": f"{type(exc).__name__}: {exc}",
                        "engine_events": [],
                        "engine_search_count": 0,
                        "tools_called": [],
                        "claims": [],
                        "lines": [],
                        "review_move_calls": 0,
                        "fallback": False,
                    }
                    # Dead/hung worker: abort remaining systems for this process tree
                    # so an outer restart can recreate workers cleanly.
                    if system in ("B", "C") and ("timed out" in str(exc) or "died" in str(exc)):
                        write_row(system, row)
                        print(f"  {system}: {row['error']}", flush=True)
                        raise
                write_row(system, row)
                status = row.get("error") or (
                    f"tier={row.get('tier')} tools={row.get('tools_called')} "
                    f"rm={row.get('review_move_calls')} model={row.get('model_resolved') or row.get('model')}"
                )
                print(f"  {system}: {status}  {row.get('total_ms', 0):.0f}ms", flush=True)
                _ = t0

        run_manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
        # completeness
        completeness = {}
        for s in ("A", "B", "C"):
            rows = list((RAW / s.lower()).glob("*.json"))
            ok = 0
            err = 0
            for p in rows:
                r = json.loads(p.read_text())
                if r.get("error") or not r.get("answer"):
                    err += 1
                else:
                    ok += 1
            completeness[s] = {"files": len(rows), "ok": ok, "errors": err}
        run_manifest["completeness"] = completeness
        (OUT / "run_manifest.json").write_text(json.dumps(run_manifest, indent=2) + "\n")
        print(json.dumps({"completeness": completeness}, indent=2), flush=True)
    finally:
        for proc, label in ((proc_b, "B"), (proc_c, "C")):
            try:
                if proc.stdin:
                    proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    proc.stdin.flush()
            except Exception:  # noqa: BLE001
                pass
            try:
                proc.terminate()
            except Exception:  # noqa: BLE001
                pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chess-url", default=os.environ.get("CHESS_API_URL", "http://127.0.0.1:8064"))
    ap.add_argument("--coach-root", default="")
    ap.add_argument("--worker", choices=["B", "C"], default=None)
    ap.add_argument("--smoke", action="store_true", help="4-case smoke (1 per stratum from human_24)")
    ap.add_argument("--only", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--skip-existing", action="store_true", default=True)
    ap.add_argument("--no-skip-existing", action="store_false", dest="skip_existing")
    args = ap.parse_args()
    asyncio.run(amain(args))


if __name__ == "__main__":
    main()

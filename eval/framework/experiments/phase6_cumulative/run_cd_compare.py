#!/usr/bin/env python3
"""Interleaved System C vs System D generation for phase6_cumulative_cd_v1."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[3]
CASES = [json.loads(l) for l in (OUT / "cases.jsonl").read_text().splitlines() if l.strip()]
RAW_C = OUT / "raw" / "C"
RAW_D = OUT / "raw" / "D"
PY_D = ROOT / "services" / "coach" / ".venv" / "bin" / "python"
ASK = OUT / "ask_one.py"

COACH_C = Path("/tmp/coach-system-c-50bc438/services/coach")
COACH_D = ROOT / "services" / "coach"


def run_one(system: str, case: dict, chess_url: str) -> dict:
    raw_dir = RAW_C if system == "C" else RAW_D
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_path = raw_dir / f"{case['id']}.json"
    if out_path.exists() and not os.environ.get("FORCE_REGEN"):
        return json.loads(out_path.read_text())

    case_path = raw_dir / f"_case_{case['id']}.json"
    case_path.write_text(json.dumps(case))
    coach = COACH_C if system == "C" else COACH_D
    py = str(PY_D)  # shared venv with deps
    env = os.environ.copy()
    env["PYTHONPATH"] = str(coach.resolve())
    # isolate: clear coach modules by fresh process each time
    cmd = [
        py,
        str(ASK),
        "--system",
        system,
        "--coach-root",
        str(coach),
        "--chess-url",
        chess_url,
        "--case-json",
        str(case_path),
    ]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    wall = round(time.perf_counter() - t0, 3)
    if proc.returncode != 0:
        row = {
            "id": case["id"],
            "system": system,
            "error": f"ask_one exit {proc.returncode}: {proc.stderr[-2000:]}",
            "stdout_tail": proc.stdout[-1000:],
            "latency_s": wall,
        }
    else:
        # last JSON line
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
        if not lines:
            row = {
                "id": case["id"],
                "system": system,
                "error": "no JSON in stdout",
                "stdout_tail": proc.stdout[-1000:],
                "stderr_tail": proc.stderr[-1000:],
                "latency_s": wall,
            }
        else:
            row = json.loads(lines[-1])
            row["subprocess_wall_s"] = wall
    out_path.write_text(json.dumps(row, indent=2) + "\n")
    return row


def main():
    chess_url = os.environ.get("CHESS_API_URL", "http://127.0.0.1:8064").rstrip("/")
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY required")
    # health
    import urllib.request

    health = json.loads(urllib.request.urlopen(chess_url + "/v1/health", timeout=5).read())
    print("health", health)

    # verify System C SHAs
    import hashlib as _h

    for name, exp in (
        ("prompts.py", "c3a79d7adbaf376a846822951512c2f7f9234ca4bbf00bfb53bc15a0df2ddbf6"),
        ("tools.py", "87975a479f06e0802a9825a124f4a5dea664c072369796df8abf8bb1defb10ce"),
    ):
        h = _h.sha256((COACH_C / "coach" / name).read_bytes()).hexdigest()
        if h != exp:
            raise SystemExit(f"System C {name} SHA mismatch: {h}")

    results = {"C": [], "D": []}
    # Interleave: for each case, C then D (or alternate starting system by index)
    for i, case in enumerate(CASES):
        order = ("C", "D") if i % 2 == 0 else ("D", "C")
        for system in order:
            print(f"[{i+1}/24] {system} {case['id']} ...", flush=True)
            row = run_one(system, case, chess_url)
            results[system].append(row)
            err = row.get("error")
            print(
                f"  -> err={err!r} tools={row.get('tools_called')} "
                f"latency={row.get('latency_s')} cost_raw={row.get('cost_usd_raw')} "
                f"cost_fix={row.get('cost_usd_repaired')}",
                flush=True,
            )

    summary = {
        "schema": "phase6_cumulative_generation_v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": "phase6_cumulative_cd_v1",
        "cases_sha256": json.loads((OUT / "MANIFEST.json").read_text())["cases_sha256"],
        "health": health,
        "n_cases": len(CASES),
        "systems": {},
    }
    for system in ("C", "D"):
        rows = results[system]
        summary["systems"][system] = {
            "n": len(rows),
            "errors": sum(1 for r in rows if r.get("error")),
            "missing_answer": sum(1 for r in rows if not r.get("answer") and not r.get("error")),
            "error_ids": [r["id"] for r in rows if r.get("error")],
            "mean_latency_s": round(
                sum(r.get("latency_s") or 0 for r in rows) / max(1, len(rows)), 3
            ),
            "mean_llm_calls": round(
                sum((r.get("usage") or {}).get("llm_calls") or 0 for r in rows) / max(1, len(rows)), 3
            ),
            "sum_cost_usd_repaired": round(
                sum(r.get("cost_usd_repaired") or 0 for r in rows), 6
            ),
            "sum_cost_usd_raw": round(sum((r.get("cost_usd_raw") or 0) for r in rows), 6),
        }
    (OUT / "generation_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Phase 7C deterministic opening diagnostics (routing + context packages).

Does not require an LLM key. Writes eval/reports/_phase7c_diagnostics.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "chess-engine"))
sys.path.insert(0, str(ROOT / "services" / "coach"))

from chess_service.handlers.opening_context import opening_context  # noqa: E402
from coach.opening_intent import route_opening_intent  # noqa: E402


def main() -> None:
    qs = json.loads((Path(__file__).parent / "questions.json").read_text())
    rows = []
    for q in qs:
        t0 = time.perf_counter()
        route = route_opening_intent(q["question"], ply_count=len(q.get("sans") or []))
        body = {
            "question": q["question"],
            "projection": route.projection or "general_opening_explanation",
            "execution_path": route.path if route.path != "none" else "conceptual_synthesis",
            "opening_query": q.get("opening_query") or route.opening_query,
            "contrast_with": q.get("contrast_with") or route.contrast_with,
            "include_trajectories": route.path != "direct_lookup",
        }
        if q.get("sans") is not None:
            body["sans"] = q.get("sans")
        resp = opening_context(body)
        rows.append(
            {
                "id": q["id"],
                "question": q["question"],
                "expect_path": q.get("expect_path"),
                "routed_path": route.path,
                "path_match": route.path == q.get("expect_path"),
                "routed_projection": route.projection,
                "prompt_bytes": (resp.get("prompt_context") or {}).get("serialized_bytes"),
                "package_bytes": (resp.get("package") or {}).get("serialized_bytes"),
                "direct_answer": resp.get("direct_answer"),
                "prompt_text": resp.get("prompt_text"),
                "concepts": [
                    ((c.get("concept") or {}).get("id"))
                    for c in (resp.get("package") or {}).get("concepts") or []
                ],
                "meta": resp.get("meta"),
                "timing_ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        )
    out = {
        "schema": "phase7c_diagnostics_v1",
        "mode": "deterministic_context_and_routing",
        "live_llm": False,
        "n": len(rows),
        "path_match_rate": round(sum(1 for r in rows if r["path_match"]) / max(1, len(rows)), 3),
        "rows": rows,
    }
    dest = ROOT / "eval" / "reports" / "_phase7c_diagnostics.json"
    dest.write_text(json.dumps(out, indent=2))
    print(f"wrote {dest} path_match={out['path_match_rate']}")


if __name__ == "__main__":
    main()

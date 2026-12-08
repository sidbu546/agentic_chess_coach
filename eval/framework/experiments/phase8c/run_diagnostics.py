#!/usr/bin/env python3
"""Phase 8C end-to-end engineering diagnostics (frozen cases).

Uses the coach with QueueLLM/scripted synthesis when live credentials are absent.
Records routing, tools, and context sizes. Does not claim mocked answers are live LLM coaching.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "packages" / "analysis-schema" / "mock"))
sys.path.insert(0, str(ROOT / "services" / "coach"))

import server as mock_server  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from coach.app import create_app  # noqa: E402
from coach.config import Settings  # noqa: E402
from coach.endgame_intent import resolve_domain_routes  # noqa: E402
from tests.conftest import QueueLLM, answer  # noqa: E402

CASES = [
    {"id": "1_terminal", "q": "Is this checkmate?", "fen": "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", "expect_model": "deterministic-endgame"},
    {"id": "2_opposition", "q": "What is opposition?", "fen": "8/8/8/3k4/8/3K4/3P4/8 w - - 0 1"},
    {"id": "3_kr_mate", "q": "How do I checkmate with a rook?", "fen": "4k3/8/8/8/8/4K3/8/R7 w - - 0 1"},
    {"id": "4_krk_partial", "q": "What should I do next in this rook mate?", "fen": "8/8/8/8/8/1K5R/8/1k6 w - - 0 1"},
    {"id": "5_kpk_draw", "q": "Is this a win with opposition?", "fen": "8/8/8/4k3/8/4K3/4P3/8 w - - 0 1"},
    {"id": "6_lucena", "q": "Is this Lucena and how do I win?", "fen": "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"},
    {"id": "7_philidor", "q": "How do I defend with Philidor here?", "fen": "4k3/8/r7/4P3/8/8/8/4K2R b - - 0 1"},
    {"id": "8_false_lucena", "q": "Is this a Lucena position?", "fen": "8/8/8/4k3/8/4P3/4K3/2R4r w - - 0 1"},
    {"id": "9_wrong_bishop", "q": "Can Black draw with the wrong bishop?", "fen": "7k/8/8/8/8/8/7P/5B1K w - - 0 1"},
    {"id": "10_multi_win", "q": "Which moves preserve the win?", "fen": "4k3/8/8/8/8/4K3/8/7Q w - - 0 1"},
    {"id": "11_forfeit", "q": "Why was Qg7 a mistake?", "fen": "7k/8/8/8/8/8/6Q1/4K3 w - - 0 1"},
    {"id": "12_progress_worsen", "q": "Qg6 looks like progress — is it good?", "fen": "7k/8/8/8/8/8/6Q1/4K3 w - - 0 1"},
    {"id": "13_tb_fallback", "q": "What is the exact tablebase result here?", "fen": "4k3/8/8/8/8/4K3/8/7Q w - - 0 1"},
    {"id": "14_teach_unrelated", "q": "Teach me Lucena", "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"},
    {"id": "15_mixed_escalate", "q": "Explain Philidor, but is ...Ra1+ a problem here?", "fen": "4k3/8/r7/4P3/8/8/8/4K2R b - - 0 1"},
]


def main() -> int:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), mock_server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"

    results = []
    t0 = time.perf_counter()
    for case in CASES:
        o, e, domain = resolve_domain_routes(case["q"], fen=case["fen"])
        llm = QueueLLM([answer(f"[scripted diagnostic] {case['id']}: routed {e.path}/{domain}")])
        settings = Settings(chess_api_url=url, llm="scripted", db_path=":memory:")
        with TestClient(create_app(settings, llm=llm)) as client:
            started = time.perf_counter()
            res = client.post(
                "/v1/coach/ask",
                json={
                    "question": case["q"],
                    "position": {"start_fen": case["fen"], "moves": []},
                    "depth": "auto",
                },
            )
            elapsed = (time.perf_counter() - started) * 1000
        body = res.json() if res.status_code == 200 else {"error": res.text}
        ctx = ""
        if llm.calls:
            ctx = llm.calls[0]["messages"][-1]["content"]
        results.append(
            {
                "id": case["id"],
                "question": case["q"],
                "fen": case["fen"],
                "route": {"opening": o.path, "endgame": e.path, "domain": domain, "reasons": list(e.reasons)},
                "http_status": res.status_code,
                "model": body.get("model"),
                "llm_calls": (body.get("usage") or {}).get("llm_calls"),
                "tools_used": body.get("tools_used"),
                "tools_called": body.get("tools_called"),
                "answer_preview": (body.get("answer") or "")[:240],
                "latency_ms": round(elapsed, 2),
                "context_bytes": len(ctx.encode("utf-8")),
                "live_llm": False,
                "note": "Scripted/QueueLLM synthesis — not live model coaching.",
                "expect_model": case.get("expect_model"),
                "model_ok": (case.get("expect_model") is None) or body.get("model") == case.get("expect_model"),
            }
        )

    httpd.shutdown()
    out = {
        "schema": "phase8c_diagnostics_v1",
        "live_llm_available": False,
        "blocker": "OPENAI_API_KEY unset; used QueueLLM scripted synthesis",
        "total_ms": round((time.perf_counter() - t0) * 1000, 2),
        "cases": results,
    }
    path = Path(__file__).resolve().parent / "diagnostics_output.json"
    path.write_text(json.dumps(out, indent=2))
    print(json.dumps({"wrote": str(path), "cases": len(results), "total_ms": out["total_ms"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

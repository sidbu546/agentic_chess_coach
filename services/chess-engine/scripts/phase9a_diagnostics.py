#!/usr/bin/env python3
"""Phase 9A infrastructure diagnostics — timing and resource measurements."""
from __future__ import annotations

import json
import time
from pathlib import Path

from chess_service.game_analysis.config import AnalysisConfig
from chess_service.game_analysis.document import build_game_document
from chess_service.game_analysis.pipeline import run_pipeline
from chess_service.config import Settings
from chess_service.api.app import _build_pool

GAMES = {
    "scholars_mate": """
[Event "Scholar"]
1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
""",
    "quiet_ruilopez": """
[Event "Quiet"]
1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 *
""",
    "custom_endgame": {
        "start_fen": "8/8/8/4k3/8/8/4P3/4K3 w - - 0 1",
        "moves": ["e2e4", "e5d4", "e1e2", "d4e4"],
    },
}


def main() -> None:
    settings = Settings.from_env()
    pool = _build_pool(settings)
    if pool is None:
        raise SystemExit("Stockfish pool unavailable")
    out = []
    try:
        for name, src in GAMES.items():
            doc = build_game_document(src if isinstance(src, dict) else {"pgn": src})
            for order in ("forward", "reverse"):
                cfg = AnalysisConfig(
                    stage1_depth=10,
                    stage2_depth=14,
                    stage2_max_positions=4,
                    search_order=order,  # type: ignore[arg-type]
                )
                t0 = time.monotonic()
                result = run_pipeline(doc, pool, cfg)
                row = {
                    "game": name,
                    "order": order,
                    "moves": doc.move_count(),
                    "positions_analyzed": result.diagnostics.get("positions_analyzed"),
                    "search_count": result.diagnostics.get("search_count"),
                    "nodes_total": result.diagnostics.get("nodes_total"),
                    "stage1_ms": result.diagnostics.get("stage1_ms"),
                    "stage2_ms": result.diagnostics.get("stage2_ms"),
                    "elapsed_ms": result.diagnostics.get("elapsed_ms"),
                    "wall_ms": int((time.monotonic() - t0) * 1000),
                    "cache_hits": result.diagnostics.get("cache_hits"),
                    "cache_misses": result.diagnostics.get("cache_misses"),
                    "critical_moments": len(result.critical_moments),
                    "status": result.status,
                }
                out.append(row)
                print(json.dumps(row))
    finally:
        pool.stop()

    dest = Path(__file__).resolve().parents[3] / "eval" / "reports" / "_phase9a_diagnostics.json"
    # Prefer repo-local docs under chess-engine if eval/reports is cluttered with untracked files.
    dest = Path(__file__).resolve().parents[1] / "docs" / "phase9a_diagnostics.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2))
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()

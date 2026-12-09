#!/usr/bin/env python3
"""Phase 9B Game Review diagnostics on representative games."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chess_service.api.app import _build_pool
from chess_service.config import Settings
from chess_service.game_analysis.config import AnalysisConfig
from chess_service.game_analysis.document import build_game_document
from chess_service.game_analysis.pipeline import run_pipeline

GAMES = {
    "scholars": """
[Event "Scholar"]
[Result "1-0"]
1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
""",
    "quiet_ruylopaz": """
[Event "Quiet"]
[Result "*"]
1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3 O-O *
""",
    "italian_tactical": """
[Event "Italian"]
[Result "1-0"]
1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+ 7. Nc3 Nxe4 8. O-O Nxc3
9. bxc3 Bxc3 10. Qb3 d5 11. Bxd5 O-O 12. Bxf7+ Kh8 13. Qxc3 Rxf7 14. Ng5 Qxg5 15. Bxg5 1-0
""",
}


def main() -> int:
    settings = Settings.from_env()
    pool = _build_pool(settings)
    if pool is None:
        raise SystemExit("Stockfish pool unavailable")
    out = {"methodology": "knightlife.game_review.v1", "games": {}}
    try:
        for name, pgn in GAMES.items():
            doc = build_game_document({"pgn": pgn})
            cfg = AnalysisConfig(
                stage1_depth=10,
                stage1_multipv=3,
                stage2_depth=14,
                stage2_max_positions=6,
                search_order="forward",
            )
            t0 = time.monotonic()
            result = run_pipeline(doc, pool, cfg)
            elapsed = time.monotonic() - t0
            report = result.review_report or {}
            counts = (report.get("classification_counts") or {}).get("total") or {}
            out["games"][name] = {
                "move_count": doc.move_count(),
                "elapsed_s": round(elapsed, 3),
                "diagnostics": {
                    k: result.diagnostics.get(k)
                    for k in (
                        "search_count",
                        "stage1_ms",
                        "stage2_ms",
                        "stage_c_ms",
                        "stage_de_ms",
                        "class_candidates_screened",
                        "brilliant_count",
                        "great_count",
                        "miss_count",
                        "cache_hits",
                        "cache_misses",
                        "history_board",
                    )
                },
                "white_accuracy": (report.get("white") or {}).get("accuracy"),
                "black_accuracy": (report.get("black") or {}).get("accuracy"),
                "coverage": report.get("evidence_coverage"),
                "classification_counts": counts,
                "critical_moment_count": len(report.get("critical_moments") or []),
                "sample_moves": [
                    {
                        "ply": m.get("ply"),
                        "san": m.get("played_san"),
                        "primary": m.get("primary"),
                        "es_loss": m.get("expected_score_loss"),
                        "reasons": (m.get("reason_codes") or [])[:2],
                    }
                    for m in (report.get("moves") or [])[:12]
                ],
            }
            print(f"{name}: {elapsed:.2f}s searches={result.diagnostics.get('search_count')} "
                  f"W={out['games'][name]['white_accuracy']} B={out['games'][name]['black_accuracy']} "
                  f"counts={counts}")
    finally:
        pass

    dest = ROOT / "docs" / "phase9b_diagnostics.json"
    dest.write_text(json.dumps(out, indent=2))
    print(f"wrote {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

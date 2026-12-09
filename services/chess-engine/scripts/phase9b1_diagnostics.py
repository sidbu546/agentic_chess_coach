#!/usr/bin/env python3
"""Phase 9B.1 — full-length Game Review diagnostics + same-evidence En Croissant ref."""
from __future__ import annotations

import json
import math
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
from chess_service.skills.policy import expected_score, score_to_mover_cp

# Documented En Croissant ordinary bands (docs + public guides): win% loss on 0–100 scale.
# Win% = 100 / (1+exp(-k*cp)) with k=0.00368208  (equivalent to 100 * our expected_score).
# !! sacrifice+only-sound; ! punish; ?! 5–10; ? 10–20; ?? ≥20. No Miss/Book/Best taxonomy.


def ec_win_pct_from_cp(cp: int) -> float:
    return 100.0 / (1.0 + math.exp(-0.00368208 * cp))


def ec_ordinary_from_win_loss(loss_pp: float) -> str:
    if loss_pp < 5:
        return "ok_or_best"  # EC has no Best/Excellent/Good split in report table
    if loss_pp < 10:
        return "dubious"
    if loss_pp < 20:
        return "mistake"
    return "blunder"


def map_kl_to_ec_comparable(primary: str) -> str | None:
    return {
        "inaccuracy": "dubious",
        "mistake": "mistake",
        "blunder": "blunder",
        "brilliant": "brilliant",
        "great": "good_excl",  # EC "!" ≈ punish / only-sound — not identical
        "best": "ok_or_best",
        "excellent": "ok_or_best",
        "good": "ok_or_best",
        "book": None,  # no EC equivalent
        "miss": None,
        "unclassified": None,
    }.get(primary)


GAMES = {
    "scholars_short": {
        "pgn": """[Event "Scholar"][Result "1-0"]
1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0""",
        "tags": ["tactical", "decisive", "short"],
    },
    "quiet_ruylopaz": {
        "pgn": """[Event "Quiet Ruy"][Result "*"]
1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6
8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 *""",
        "tags": ["quiet", "opening"],
    },
    "italian_tactical": {
        "pgn": """[Event "Italian"][Result "1-0"]
1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+ 7. Nc3 Nxe4
8. O-O Nxc3 9. bxc3 Bxc3 10. Qb3 d5 11. Bxd5 O-O 12. Bxf7+ Kh8 13. Qxc3 Rxf7
14. Ng5 Qxg5 15. Bxg5 1-0""",
        "tags": ["tactical", "decisive", "sacrifice_like"],
    },
    # Morphy vs Duke/Count — classic tactical miniature (~34 plies)
    "morphy_opera": {
        "pgn": """[Event "Opera Game"][White "Morphy"][Black "Duke Karl / Count Isouard"][Result "1-0"]
1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7
8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7
14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0""",
        "tags": ["tactical", "decisive", "sacrifice", "~34plies"],
    },
    "quiet_strategic_60": {
        "pgn": """[Event "Quiet strategic development"][Result "*"]
1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5 7. Bb3 d6 8. c3
O-O 9. h3 Nb8 10. d4 Nbd7 11. g3 h5 12. Be3 Nb6 13. Bc1 Bd7 14. Ng5 Be6 15. a3
Qd7 16. Be3 Rfd8 17. Ra2 Qe8 18. Qc1 c6 19. g4 Nfd5 20. Ba4 Rdb8 21. Ra1 Kf8
22. Bd1 Rd8 23. Nd2 Nf4 24. Ndf3 Ng2 25. b3 f5 26. Nd2 f4 27. Re2 Bf7 28. Kh1
c5 29. Rb1 f3 30. Nc4 h4 *""",
        "tags": ["quiet", "strategic", "~60plies"],
    },
    "immortal_game": {
        "pgn": """[Event "London"][Site "London ENG"][Date "1851.06.21"][Result "1-0"]
[White "Adolf Anderssen"][Black "Lionel Adalbert Bagration Felix Kieseritzky"]
1.e4 e5 2.f4 exf4 3.Bc4 Qh4+ 4.Kf1 b5 5.Bxb5 Nf6 6.Nf3 Qh6 7.d3 Nh5 8.Nh4 Qg5
9.Nf5 c6 10.g4 Nf6 11.Rg1 cxb5 12.h4 Qg6 13.h5 Qg5 14.Qf3 Ng8 15.Bxf4 Qf6
16.Nc3 Bc5 17.Nd5 Qxb2 18.Bd6 Bxg1 19.e5 Qxa1+ 20.Ke2 Na6 21.Nxg7+ Kd8
22.Qf6+ Nxf6 23.Be7# 1-0""",
        "tags": ["tactical", "decisive", "sacrifice", "mistakes", "~46plies"],
    },
}


def summarize(name: str, tags: list[str], doc, result) -> dict:
    report = result.review_report or {}
    counts = (report.get("classification_counts") or {}).get("total") or {}
    moves = report.get("moves") or []
    comparable = []
    agree = disagree = skipped = 0
    for m in moves:
        pa = None
        # Rebuild comparable EC ordinary from stored scores when present
        # Find ply evidence
        ply = m.get("ply")
        ev = result.plies.get(ply) if ply is not None else None
        ec_label = None
        if ev and ev.played_assessment and ev.played_assessment.best_score and ev.played_assessment.played_score:
            mover_white = ev.side_to_move == "white"
            bcp = score_to_mover_cp(ev.played_assessment.best_score, mover_white)
            pcp = score_to_mover_cp(ev.played_assessment.played_score, mover_white)
            # EC uses win% on mover-normalized cp; loss in percentage points
            loss_pp = ec_win_pct_from_cp(bcp) - ec_win_pct_from_cp(pcp)
            if loss_pp < 0:
                loss_pp = 0
            ec_label = ec_ordinary_from_win_loss(loss_pp)
        kl = m.get("primary")
        mapped = map_kl_to_ec_comparable(kl or "")
        row = {
            "ply": ply,
            "san": m.get("played_san"),
            "kl": kl,
            "es_loss": m.get("expected_score_loss"),
            "ec_same_evidence": ec_label,
            "kl_mapped": mapped,
        }
        if mapped is None or ec_label is None:
            skipped += 1
        elif mapped == ec_label or (mapped == "ok_or_best" and ec_label == "ok_or_best"):
            agree += 1
        elif mapped == "brilliant" or mapped == "good_excl":
            skipped += 1  # exceptional — not ordinary agreement
        else:
            # Major if best-ish vs blunder
            major = (mapped == "ok_or_best" and ec_label == "blunder") or (
                mapped == "blunder" and ec_label == "ok_or_best"
            )
            row["major_disagreement"] = major
            disagree += 1
        comparable.append(row)

    return {
        "name": name,
        "tags": tags,
        "move_count": doc.move_count(),
        "config": result.config,
        "white_accuracy": (report.get("white") or {}).get("accuracy"),
        "black_accuracy": (report.get("black") or {}).get("accuracy"),
        "coverage": report.get("evidence_coverage"),
        "classification_counts": counts,
        "unclassified": counts.get("unclassified", 0),
        "critical_moments": [
            {"ply": c.get("ply"), "san": c.get("san"), "classification": c.get("classification")}
            for c in (report.get("critical_moments") or [])[:12]
        ],
        "diagnostics": {
            k: result.diagnostics.get(k)
            for k in (
                "search_count",
                "stage1_ms",
                "stage2_ms",
                "stage_c_ms",
                "stage_de_ms",
                "elapsed_ms",
                "class_candidates_screened",
                "class_deepen_plies",
                "brilliant_count",
                "great_count",
                "miss_count",
                "cache_hits",
                "cache_misses",
                "history_board",
            )
        },
        "sample_moves": [
            {
                "ply": m.get("ply"),
                "san": m.get("played_san"),
                "primary": m.get("primary"),
                "ordinary": m.get("ordinary"),
                "es_loss": m.get("expected_score_loss"),
                "reasons": (m.get("reason_codes") or [])[:3],
                "book": m.get("book"),
            }
            for m in moves[:20]
        ],
        "encroissant_same_evidence": {
            "method": "documented_winpct_bands_on_identical_stored_scores",
            "product_run": False,
            "blocker": "En Croissant GUI/source not runnable in this environment; using public docs + inspected formula",
            "comparable_moves": len(comparable),
            "ordinary_agree": agree,
            "ordinary_disagree": disagree,
            "skipped_noncomparable": skipped,
            "rows": comparable[:40],
        },
    }


def main() -> int:
    settings = Settings.from_env()
    pool = _build_pool(settings)
    if pool is None:
        raise SystemExit("Stockfish pool unavailable")
    out = {
        "phase": "9B.1",
        "methodology": "knightlife.game_review.v1",
        "accuracy": "knightlife.accuracy.v1",
        "book_hide_gap": 0.05,
        "games": {},
    }
    cfg = AnalysisConfig(
        stage1_depth=10,
        stage1_multipv=3,
        stage2_depth=14,
        stage2_max_positions=8,
        search_order="forward",
    )
    for name, spec in GAMES.items():
        doc = build_game_document({"pgn": spec["pgn"]})
        t0 = time.monotonic()
        result = run_pipeline(doc, pool, cfg)
        elapsed = time.monotonic() - t0
        row = summarize(name, spec["tags"], doc, result)
        row["elapsed_s"] = round(elapsed, 3)
        out["games"][name] = row
        print(
            f"{name}: plies={row['move_count']} {elapsed:.1f}s "
            f"W={row['white_accuracy']} B={row['black_accuracy']} "
            f"counts={row['classification_counts']} "
            f"EC agree={row['encroissant_same_evidence']['ordinary_agree']} "
            f"disagree={row['encroissant_same_evidence']['ordinary_disagree']}"
        )

    dest = ROOT / "docs" / "phase9b1_diagnostics.json"
    dest.write_text(json.dumps(out, indent=2))
    print(f"wrote {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

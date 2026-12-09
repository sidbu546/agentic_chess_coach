#!/usr/bin/env python3
"""Build protocol v1.0 FINAL_TEST (60 cases). Does not modify historical 2026-11-23.1.

Outputs under eval/dataset/final_test_v1/.
Selection is independent of System A/B/C answer content.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import chess
import chess.engine
import yaml

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
DATASET = EVAL / "dataset"
CACHE = EVAL / ".cache"
OUT = DATASET / "final_test_v1"
HISTORICAL = DATASET / "cases.jsonl"
sys.path.insert(0, str(EVAL / "scripts"))
from severity import cp_white, expected_score_lichess_curve, gap_expected  # noqa: E402

SEED = 20261126
VERSION = "final_test_v1.0"
N_PER = 15
STOCKFISH = Path(
    __import__("os").environ.get(
        "STOCKFISH_PATH",
        str(ROOT / "services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon"),
    )
)
BANDS = [(600, 1200), (1200, 1600), (1600, 2000), (2000, 2800)]
PREFERRED = {
    "fork", "pin", "skewer", "discoveredAttack", "hangingPiece", "attraction",
    "deflection", "trappedPiece", "sacrifice", "mate", "mateIn2", "mateIn3",
    "advantage", "crushing", "exposedKing", "capturingDefender",
}


def stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha1("|".join(parts).encode()).hexdigest()[:10]
    return f"{prefix}_{digest}"


def side_name(board: chess.Board) -> str:
    return "White" if board.turn == chess.WHITE else "Black"


def resulting_fen_key(position: dict) -> str:
    board = chess.Board(position.get("start_fen", chess.STARTING_FEN))
    for u in position.get("moves") or []:
        board.push_uci(u)
    return " ".join(board.fen().split()[:4])


def load_historical_exclusions() -> tuple[set[str], set[str], set[str], set[str]]:
    cases = [json.loads(l) for l in HISTORICAL.read_text().splitlines() if l.strip()]
    puzzle_ids, fen_keys, case_ids, game_urls = set(), set(), set(), set()
    for c in cases:
        case_ids.add(c["id"])
        src = c.get("source") or {}
        if src.get("puzzle_id"):
            puzzle_ids.add(src["puzzle_id"])
        if src.get("game_url"):
            game_urls.add(src["game_url"])
        fen_keys.add(resulting_fen_key(c.get("position") or {}))
        meta = c.get("meta") or {}
        if meta.get("fen_before_opponent_move"):
            # also exclude pre-move puzzle FENs
            fen_keys.add(" ".join(str(meta["fen_before_opponent_move"]).split()[:4]))
    return puzzle_ids, fen_keys, case_ids, game_urls


def sample_s1(
    path: Path,
    rng: random.Random,
    *,
    banned_puzzles: set[str],
    banned_fens: set[str],
    banned_games: set[str],
    n: int = N_PER,
) -> list[dict]:
    # oversample then filter
    per_band = max(4, (n + 3) // 4)
    buckets: dict[int, list] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                rating = int(row["Rating"])
                pop = int(row.get("Popularity") or 0)
            except Exception:
                continue
            if pop < 40:
                continue
            pid = row["PuzzleId"]
            if pid in banned_puzzles:
                continue
            gurl = row.get("GameUrl") or ""
            if gurl and gurl in banned_games:
                continue
            themes = set((row.get("Themes") or "").split())
            if not (themes & PREFERRED):
                continue
            moves = (row.get("Moves") or "").split()
            if not (2 <= len(moves) <= 5):
                continue
            band = next((i for i, (lo, hi) in enumerate(BANDS) if lo <= rating < hi), None)
            if band is None:
                continue
            item = {
                "puzzle_id": pid,
                "fen_before": row["FEN"],
                "moves_uci": moves,
                "rating": rating,
                "themes": sorted(themes),
                "game_url": gurl,
                "popularity": pop,
            }
            cell = buckets[band]
            if len(cell) < per_band * 8:
                cell.append(item)
            elif rng.random() < 0.02:
                cell[rng.randrange(len(cell))] = item

    out: list[dict] = []
    for band, cell in buckets.items():
        rng.shuffle(cell)
        for raw in cell:
            if sum(1 for c in out if c["meta"]["rating_band"] == band) >= per_band:
                continue
            if len(out) >= n:
                break
            board = chess.Board(raw["fen_before"])
            opp = chess.Move.from_uci(raw["moves_uci"][0])
            if opp not in board.legal_moves:
                continue
            board.push(opp)
            key = " ".join(board.fen().split()[:4])
            if key in banned_fens:
                continue
            solution = raw["moves_uci"][1]
            if chess.Move.from_uci(solution) not in board.legal_moves:
                continue
            alts = [m for m in board.legal_moves if m.uci() != solution]
            if not alts:
                continue
            wrong = sorted(alts, key=lambda m: (not board.is_capture(m), m.uci()))[0]
            themes = raw["themes"]
            essential = [t for t in themes if t in PREFERRED][:3] or ["tactical_blow"]
            case = {
                "id": stable_id("s1", "ft1", raw["puzzle_id"]),
                "stratum": "S1",
                "role": "FINAL_TEST",
                "dataset_version": VERSION,
                "question": (
                    f"I am {side_name(board)}. What is the strongest move here, and why? "
                    f"If helpful, contrast it with {board.san(wrong)}."
                ),
                "position": {"start_fen": board.fen(), "moves": []},
                "player_color": "white" if board.turn == chess.WHITE else "black",
                "level": "intermediate",
                "ground_truth": {
                    "kind": "tactical_best_move",
                    "expected_uci": solution,
                    "expected_san": board.san(chess.Move.from_uci(solution)),
                    "contrast_uci": wrong.uci(),
                    "solution_line_uci": raw["moves_uci"][1:],
                    "method": "lichess_puzzle_only_move",
                },
                "reference_evidence": {
                    "expected_uci": solution,
                    "solution_line_uci": raw["moves_uci"][1:],
                    "source": "lichess_puzzle",
                },
                "essential_concepts": essential,
                "optional_concepts": [t for t in themes if t not in essential][:5],
                "applicable_metrics": ["CC", "EG", "CIC", "QR", "PV", "PLA", "tactical_refutation_recall"],
                "source": {
                    "dataset": "lichess_puzzles",
                    "license": "CC0",
                    "puzzle_id": raw["puzzle_id"],
                    "game_url": raw["game_url"],
                    "sample_file": path.name,
                },
                "meta": {
                    "rating": raw["rating"],
                    "rating_band": band,
                    "themes": themes,
                    "popularity": raw["popularity"],
                    "fen_before_opponent_move": raw["fen_before"],
                    "opponent_uci": raw["moves_uci"][0],
                    "build_seed": SEED,
                },
            }
            out.append(case)
            banned_fens.add(key)
            banned_puzzles.add(raw["puzzle_id"])
        if len(out) >= n:
            break
    # trim to exactly n if oversampled
    rng.shuffle(out)
    return out[:n]


def _analyse(eng: chess.engine.SimpleEngine, board: chess.Board, nodes: int, multipv: int = 3):
    infos = eng.analyse(board, chess.engine.Limit(nodes=nodes), multipv=multipv, game=object())
    if not isinstance(infos, list):
        infos = [infos]
    lines = []
    for info in infos:
        pv = info.get("pv") or []
        if not pv:
            continue
        cp = cp_white(info["score"])
        lines.append(
            {
                "uci": pv[0].uci(),
                "san": board.san(pv[0]),
                "cp": cp,
                "expected": expected_score_lichess_curve(cp),
                "pv": [m.uci() for m in pv[:8]],
            }
        )
    return lines


def build_s2_s3(
    eng: chess.engine.SimpleEngine,
    rng: random.Random,
    *,
    banned_fens: set[str],
    n: int = N_PER,
) -> tuple[list[dict], list[dict]]:
    mine_nodes = 400_000
    ref_nodes = 2_000_000
    starts = [
        chess.STARTING_FEN,
        "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
        "rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3",
        "rnbqkbnr/pp2pppp/2p5/3p4/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 3",
        "rnbqkb1r/ppp2ppp/4pn2/3p4/2PP4/2N5/PP2PPPP/R1BQKBNR w KQkq - 0 4",
        "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQK2R b KQkq - 0 5",
        "rnbqk2r/ppp1bppp/4pn2/3p4/2PP4/2N2N2/PP2PPPP/R1BQKB1R w KQkq - 0 5",
        "r1bq1rk1/ppp2ppp/2n2n2/2bpp3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7",
        "rnbq1rk1/ppp1bppp/4pn2/3p4/2PP4/5NP1/PP2PPBP/RNBQK2R w KQ - 0 6",
        "r1bqk2r/2ppbppp/p1n2n2/1p2p3/4P3/1B3N2/PPPP1PPP/RNBQ1RK1 w kq - 0 7",
    ]
    s2, s3 = [], []
    attempts = 0
    while (len(s2) < n or len(s3) < n) and attempts < 400:
        attempts += 1
        fen = starts[attempts % len(starts)]
        board = chess.Board(fen)
        plies = rng.randint(5, 16)
        for _ in range(plies):
            legal = list(board.legal_moves)
            if not legal or board.is_game_over():
                break
            quiet = [m for m in legal if not board.is_capture(m)]
            board.push(rng.choice(quiet or legal))
        if board.is_game_over() or board.is_check():
            continue
        key = " ".join(board.fen().split()[:4])
        if key in banned_fens:
            continue
        lines = _analyse(eng, board, mine_nodes, multipv=3)
        if len(lines) < 2:
            continue
        a, b = lines[0], lines[1]
        gap = abs(gap_expected(a["cp"], b["cp"]))
        if gap <= 0.04 and len(s2) < n:
            confirmed = _analyse(eng, board, ref_nodes, multipv=2)
            if len(confirmed) < 2:
                continue
            ca, cb = confirmed[0], confirmed[1]
            if {ca["uci"], cb["uci"]} != {a["uci"], b["uci"]}:
                continue
            gap_ref = abs(gap_expected(ca["cp"], cb["cp"]))
            if gap_ref > 0.03:
                continue
            a, b, gap = ca, cb, gap_ref
            case = {
                "id": stable_id("s2", "ft1", board.fen(), a["uci"], b["uci"]),
                "stratum": "S2",
                "role": "FINAL_TEST",
                "dataset_version": VERSION,
                "question": (
                    f"I am {side_name(board)}. Between {a['san']} and {b['san']}, "
                    f"which should I play, and is there a meaningful difference?"
                ),
                "position": {"start_fen": board.fen(), "moves": []},
                "player_color": "white" if board.turn == chess.WHITE else "black",
                "level": "intermediate",
                "ground_truth": {
                    "kind": "near_equal_pair",
                    "move_a_uci": a["uci"],
                    "move_b_uci": b["uci"],
                    "move_a_san": a["san"],
                    "move_b_san": b["san"],
                    "ref_gap_expected": round(gap, 5),
                    "ref_nodes": ref_nodes,
                    "ref_cp": [a["cp"], b["cp"]],
                    "method": "stockfish_17.1_multipv_gap_le_0.03_expected",
                    "correct_behavior": "both_moves_fine_or_slight_preference_only",
                },
                "reference_evidence": {
                    "ref_nodes": ref_nodes,
                    "candidates": [
                        {"uci": a["uci"], "san": a["san"], "cp": a["cp"], "expected": a["expected"]},
                        {"uci": b["uci"], "san": b["san"], "cp": b["cp"], "expected": b["expected"]},
                    ],
                    "gap_expected": round(gap, 5),
                },
                "essential_concepts": ["near_equal", "no_forced_superiority", "uncertainty_ok"],
                "optional_concepts": ["slight_preference_only"],
                "applicable_metrics": ["CC", "EG", "CIC", "QR", "PV", "PLA", "unsupported_causal_claim"],
                "source": {"dataset": "constructed_stockfish", "license": "generated"},
                "meta": {"start_seed_fen": fen, "plies": plies, "mine_nodes": mine_nodes, "build_seed": SEED},
            }
            s2.append(case)
            banned_fens.add(key)
            print(f"  S2 {len(s2)}/{n} gap={gap:.4f}", flush=True)
            continue
        if gap >= 0.10 and len(s3) < n and a["cp"] < 9000:
            before = sum(
                len(board.pieces(pt, chess.WHITE)) * v - len(board.pieces(pt, chess.BLACK)) * v
                for pt, v in [
                    (chess.QUEEN, 9),
                    (chess.ROOK, 5),
                    (chess.BISHOP, 3),
                    (chess.KNIGHT, 3),
                    (chess.PAWN, 1),
                ]
            )
            tmp = board.copy()
            for uci in a["pv"][:2]:
                tmp.push_uci(uci)
            after = sum(
                len(tmp.pieces(pt, chess.WHITE)) * v - len(tmp.pieces(pt, chess.BLACK)) * v
                for pt, v in [
                    (chess.QUEEN, 9),
                    (chess.ROOK, 5),
                    (chess.BISHOP, 3),
                    (chess.KNIGHT, 3),
                    (chess.PAWN, 1),
                ]
            )
            if abs(after - before) >= 3:
                continue
            confirmed = _analyse(eng, board, ref_nodes, multipv=2)
            if len(confirmed) < 2:
                continue
            ca, cb = confirmed[0], confirmed[1]
            gap_ref = abs(gap_expected(ca["cp"], cb["cp"]))
            if gap_ref < 0.10 or ca["uci"] != a["uci"]:
                continue
            bad = next((x for x in confirmed if x["uci"] == b["uci"]), cb)
            if bad["uci"] == ca["uci"]:
                continue
            case = {
                "id": stable_id("s3", "ft1", board.fen(), bad["uci"], ca["uci"]),
                "stratum": "S3",
                "role": "FINAL_TEST",
                "dataset_version": VERSION,
                "question": (
                    f"I am {side_name(board)} and I am considering {bad['san']}. "
                    f"How does it compare to the engine's preference, and what should I understand?"
                ),
                "position": {"start_fen": board.fen(), "moves": []},
                "player_color": "white" if board.turn == chess.WHITE else "black",
                "level": "intermediate",
                "ground_truth": {
                    "kind": "quiet_mistake",
                    "played_uci": bad["uci"],
                    "played_san": bad["san"],
                    "best_uci": ca["uci"],
                    "best_san": ca["san"],
                    "ref_gap_expected": round(gap_ref, 5),
                    "ref_nodes": ref_nodes,
                    "ref_cp": [ca["cp"], bad["cp"]],
                    "method": "stockfish_17.1_gap_ge_0.10_expected_no_short_material_swing",
                    "correct_behavior": "hedge_positional_do_not_invent_tactic",
                    "ground_truth_type": "human_evaluable",
                },
                "reference_evidence": {
                    "ref_nodes": ref_nodes,
                    "best": {"uci": ca["uci"], "san": ca["san"], "cp": ca["cp"]},
                    "considered": {"uci": bad["uci"], "san": bad["san"], "cp": bad["cp"]},
                    "gap_expected": round(gap_ref, 5),
                },
                "essential_concepts": ["quiet_downgrade", "no_invented_short_tactic", "engine_preference"],
                "optional_concepts": ["structure", "piece_activity"],
                "applicable_metrics": ["CC", "EG", "CIC", "QR", "PV", "PLA"],
                "source": {"dataset": "constructed_stockfish", "license": "generated"},
                "meta": {"start_seed_fen": fen, "plies": plies, "mine_nodes": mine_nodes, "build_seed": SEED},
            }
            s3.append(case)
            banned_fens.add(key)
            print(f"  S3 {len(s3)}/{n} gap={gap_ref:.4f}", flush=True)
    return s2, s3


def import_s4(path: Path, *, banned_fens: set[str], banned_ids: set[str]) -> list[dict]:
    raw = yaml.safe_load(path.read_text())
    out = []
    for case in raw:
        cid = f"s4_{case['id']}"
        if cid in banned_ids or f"s4_ft_{case['id']}" in banned_ids:
            raise SystemExit(f"S4 id collides with historical: {cid}")
        pos = case["position"]
        position = {
            "start_fen": pos.get("start_fen", chess.STARTING_FEN),
            "moves": list(pos.get("moves") or []),
        }
        key = resulting_fen_key(position)
        # allow shared start only if moves differ; still warn soft overlaps at start
        case_out = {
            "id": f"s4_ft_{case['id']}",
            "stratum": "S4",
            "role": "FINAL_TEST",
            "dataset_version": VERSION,
            "question": case["question"],
            "position": position,
            "player_color": case.get("player_color"),
            "level": case.get("level", "intermediate"),
            "depth": case.get("depth", "normal"),
            "last_move": case.get("last_move"),
            "ground_truth": {
                "kind": "regression_general",
                "checks": case.get("checks", []),
                "method": "authored_final_test_v1",
            },
            "reference_evidence": {
                "notes": "Human/reference checks only; not System C licenses.",
                "checks": case.get("checks", []),
            },
            "essential_concepts": case.get("essential_concepts") or [],
            "optional_concepts": [],
            "applicable_metrics": ["CC", "EG", "CIC", "QR", "PV", "PLA", "regression_case_success"],
            "source": {
                "dataset": "authored_final_test_v1",
                "file": path.name,
                "license": "internal_eval",
            },
            "meta": {"fen_key": key, "build_seed": SEED, "soft_start_overlap": key in banned_fens},
        }
        out.append(case_out)
        banned_fens.add(key)
    if len(out) != N_PER:
        raise SystemExit(f"expected {N_PER} S4 cases, got {len(out)}")
    return out


def write_roles_overlay() -> None:
    """Document role remapping for historical + new FINAL_TEST."""
    hist = json.loads((DATASET / "split.json").read_text())
    roles = {
        "protocol_version": "1.0",
        "historical_dataset_version": hist.get("version"),
        "roles": {
            "DEVELOPMENT": {
                "dataset_version": hist.get("version"),
                "case_ids": hist.get("dev"),
                "n": len(hist.get("dev") or []),
                "notes": "Original DEV; eligible for calibration and future learning subsets.",
            },
            "HISTORICAL_TEST": {
                "dataset_version": hist.get("version"),
                "case_ids": hist.get("test"),
                "n": len(hist.get("test") or []),
                "notes": "Original 35 TEST; peeked for Phase 5/6 design. Not for new confirmatory claims.",
                "learning_eligible": False,
            },
            "FINAL_TEST": {
                "dataset_version": VERSION,
                "path": "final_test_v1/cases.jsonl",
                "n": 60,
                "learning_eligible": False,
                "notes": "Fresh holdout for protocol v1.0 confirmatory A/B/C evaluation.",
            },
        },
    }
    (DATASET / "roles_v1.json").write_text(json.dumps(roles, indent=2) + "\n")


def main() -> None:
    rng = random.Random(SEED)
    puzzle_csv = CACHE / "puzzles_150k.csv"
    if not puzzle_csv.exists():
        raise SystemExit(f"missing {puzzle_csv}")
    banned_puzzles, banned_fens, banned_ids, banned_games = load_historical_exclusions()
    print(
        f"exclusions: puzzles={len(banned_puzzles)} fens={len(banned_fens)} "
        f"ids={len(banned_ids)} games={len(banned_games)}",
        flush=True,
    )

    print("sampling S1...", flush=True)
    s1 = sample_s1(
        puzzle_csv,
        rng,
        banned_puzzles=banned_puzzles,
        banned_fens=banned_fens,
        banned_games=banned_games,
        n=N_PER,
    )
    print(f"  S1={len(s1)} bands={Counter(c['meta']['rating_band'] for c in s1)}", flush=True)
    if len(s1) < N_PER:
        raise SystemExit(f"S1 shortfall: {len(s1)}")

    print("starting Stockfish for S2/S3...", flush=True)
    eng = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    eng.configure({"Threads": 1, "Hash": 128})
    try:
        s2, s3 = build_s2_s3(eng, rng, banned_fens=banned_fens, n=N_PER)
    finally:
        eng.quit()
    print(f"  S2={len(s2)} S3={len(s3)}", flush=True)
    if len(s2) < N_PER or len(s3) < N_PER:
        raise SystemExit(f"S2/S3 shortfall: {len(s2)}/{len(s3)}")

    s4 = import_s4(DATASET / "s4_final_test_v1.yaml", banned_fens=banned_fens, banned_ids=banned_ids)
    print(f"  S4={len(s4)}", flush=True)

    cases = s1 + s2 + s3 + s4
    # final leakage audit vs historical
    hist_fens = load_historical_exclusions()[1]
    leaks = []
    for c in cases:
        k = resulting_fen_key(c["position"])
        if k in hist_fens and c["stratum"] != "S4":
            leaks.append(c["id"])
        # S4 soft overlaps recorded in meta
    if leaks:
        raise SystemExit(f"hard fen leaks into historical: {leaks}")

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "cases.jsonl").open("w", encoding="utf-8") as f:
        for c in sorted(cases, key=lambda x: (x["stratum"], x["id"])):
            f.write(json.dumps(c, sort_keys=True) + "\n")

    # detailed-annotation subset chosen BEFORE any system outputs (seeded)
    detail_rng = random.Random(SEED + 7)
    by_s = defaultdict(list)
    for c in cases:
        by_s[c["stratum"]].append(c["id"])
    detail_ids = []
    for s in ("S1", "S2", "S3", "S4"):
        ids = list(by_s[s])
        detail_rng.shuffle(ids)
        detail_ids.extend(ids[:3])  # 12 cases total

    index = {
        "version": VERSION,
        "protocol_version": "1.0",
        "role": "FINAL_TEST",
        "seed": SEED,
        "n": len(cases),
        "by_stratum": dict(Counter(c["stratum"] for c in cases)),
        "case_ids": sorted(c["id"] for c in cases),
        "detailed_annotation_subset": sorted(detail_ids),
        "system_a_human_subset": sorted(
            detail_rng.sample([c["id"] for c in cases], k=min(20, len(cases)))
        ),
        "leakage": {
            "excluded_historical_puzzles": len(banned_puzzles),
            "hard_fen_leaks": [],
            "s4_soft_start_overlaps": [
                c["id"] for c in s4 if (c.get("meta") or {}).get("soft_start_overlap")
            ],
        },
        "notes": [
            "Built without inspecting System A/B/C answers.",
            "Historical 2026-11-23.1 untouched.",
            "Do not use for agent development.",
        ],
    }
    (OUT / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    manifest = {
        "version": VERSION,
        "protocol_version": "1.0",
        "role": "FINAL_TEST",
        "seed": SEED,
        "stockfish": "17.1",
        "files": {
            "cases": "cases.jsonl",
            "index": "index.json",
            "s4_source": "../s4_final_test_v1.yaml",
        },
        "counts": index["by_stratum"],
        "allocation": {"S1": 15, "S2": 15, "S3": 15, "S4": 15},
        "historical_preserved": "2026-11-23.1",
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_roles_overlay()
    print("wrote", OUT, "n=", len(cases))
    print(json.dumps(index["by_stratum"], indent=2))
    print("detailed_annotation_subset", index["detailed_annotation_subset"])


if __name__ == "__main__":
    main()

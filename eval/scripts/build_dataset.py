#!/usr/bin/env python3
"""Build and freeze the Phase 3 evaluation dataset.

Reads Lichess puzzle CSV (CC0), constructs near-equal and quiet-mistake items with
Stockfish 17.1, imports teammate cases, then writes a versioned JSONL + split file.

Run from repo root:
  STOCKFISH_PATH=... services/chess-engine/.venv/bin/python eval/scripts/build_dataset.py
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
sys.path.insert(0, str(EVAL / "scripts"))
from severity import cp_white, expected_score_lichess_curve, gap_expected  # noqa: E402

SEED = 64
VERSION = "2026-11-23.1"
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


def sample_s1(path: Path, rng: random.Random, n_per_band: int = 14) -> list[dict]:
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
            themes = set((row.get("Themes") or "").split())
            hit = themes & PREFERRED
            if not hit:
                continue
            moves = (row.get("Moves") or "").split()
            if not (2 <= len(moves) <= 5):
                continue
            band = next((i for i, (lo, hi) in enumerate(BANDS) if lo <= rating < hi), None)
            if band is None:
                continue
            # reservoir within band
            item = {
                "puzzle_id": row["PuzzleId"],
                "fen_before": row["FEN"],
                "moves_uci": moves,
                "rating": rating,
                "themes": sorted(themes),
                "game_url": row.get("GameUrl") or "",
                "popularity": pop,
            }
            cell = buckets[band]
            if len(cell) < n_per_band * 3:
                cell.append(item)
            elif rng.random() < 0.01:
                cell[rng.randrange(len(cell))] = item

    out = []
    for band, cell in buckets.items():
        rng.shuffle(cell)
        for raw in cell:
            if len([c for c in out if c["meta"]["rating_band"] == band]) >= n_per_band:
                break
            board = chess.Board(raw["fen_before"])
            opp = chess.Move.from_uci(raw["moves_uci"][0])
            if opp not in board.legal_moves:
                continue
            board.push(opp)
            solution = raw["moves_uci"][1]
            if chess.Move.from_uci(solution) not in board.legal_moves:
                continue
            # A concrete wrong alternative: any other legal move (prefer a capture if any).
            alts = [m for m in board.legal_moves if m.uci() != solution]
            if not alts:
                continue
            wrong = sorted(alts, key=lambda m: (not board.is_capture(m), m.uci()))[0]
            case = {
                "id": stable_id("s1", raw["puzzle_id"]),
                "stratum": "S1",
                "split": None,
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
                    "themes": raw["themes"],
                    "popularity": raw["popularity"],
                    "fen_before_opponent_move": raw["fen_before"],
                    "opponent_uci": raw["moves_uci"][0],
                },
            }
            out.append(case)
    return out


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
        lines.append({"uci": pv[0].uci(), "san": board.san(pv[0]), "cp": cp,
                      "expected": expected_score_lichess_curve(cp), "pv": [m.uci() for m in pv[:8]]})
    return lines


def build_s2_s3(eng: chess.engine.SimpleEngine, rng: random.Random) -> tuple[list[dict], list[dict]]:
    """Mine near-equal pairs (S2) and quiet mistakes (S3) from seeded playouts."""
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
    ]
    s2, s3 = [], []
    attempts = 0
    while (len(s2) < 24 or len(s3) < 20) and attempts < 220:
        attempts += 1
        fen = starts[attempts % len(starts)]
        board = chess.Board(fen)
        # random quiet playout 4–14 plies
        plies = rng.randint(4, 14)
        for _ in range(plies):
            legal = list(board.legal_moves)
            if not legal or board.is_game_over():
                break
            # prefer non-captures to stay "quiet"
            quiet = [m for m in legal if not board.is_capture(m)]
            board.push(rng.choice(quiet or legal))
        if board.is_game_over() or board.is_check():
            continue
        lines = _analyse(eng, board, mine_nodes, multipv=3)
        if len(lines) < 2:
            continue
        a, b = lines[0], lines[1]
        gap = abs(gap_expected(a["cp"], b["cp"]))
        # S2: near equal at mining budget, then confirm at reference budget
        if gap <= 0.04 and len(s2) < 24:
            confirmed = _analyse(eng, board, ref_nodes, multipv=2)
            if len(confirmed) < 2:
                continue
            ca, cb = confirmed[0], confirmed[1]
            # keep only if the same two moves remain and the gap stays small
            if {ca["uci"], cb["uci"]} != {a["uci"], b["uci"]}:
                continue
            gap_ref = abs(gap_expected(ca["cp"], cb["cp"]))
            if gap_ref > 0.03:
                continue
            a, b, gap = ca, cb, gap_ref
            case = {
                "id": stable_id("s2", board.fen(), a["uci"], b["uci"]),
                "stratum": "S2",
                "split": None,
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
                "source": {"dataset": "constructed_stockfish", "license": "generated"},
                "meta": {"start_seed_fen": fen, "plies": plies, "mine_nodes": mine_nodes},
            }
            s2.append(case)
            print(f"  S2 {len(s2)}/24 gap={gap:.4f}", flush=True)
            continue
        # S3: meaningful gap, no short mate, no immediate material swing in PV1
        if gap >= 0.10 and len(s3) < 20 and a["cp"] < 9000:
            before = sum(len(board.pieces(pt, chess.WHITE)) * v - len(board.pieces(pt, chess.BLACK)) * v
                         for pt, v in [(chess.QUEEN, 9), (chess.ROOK, 5), (chess.BISHOP, 3),
                                       (chess.KNIGHT, 3), (chess.PAWN, 1)])
            tmp = board.copy()
            for uci in a["pv"][:2]:
                tmp.push_uci(uci)
            after = sum(len(tmp.pieces(pt, chess.WHITE)) * v - len(tmp.pieces(pt, chess.BLACK)) * v
                        for pt, v in [(chess.QUEEN, 9), (chess.ROOK, 5), (chess.BISHOP, 3),
                                      (chess.KNIGHT, 3), (chess.PAWN, 1)])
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
            gap = gap_ref
            a = ca
            case = {
                "id": stable_id("s3", board.fen(), bad["uci"], a["uci"]),
                "stratum": "S3",
                "split": None,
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
                    "best_uci": a["uci"],
                    "best_san": a["san"],
                    "ref_gap_expected": round(gap, 5),
                    "ref_nodes": ref_nodes,
                    "ref_cp": [a["cp"], bad["cp"]],
                    "method": "stockfish_17.1_gap_ge_0.10_expected_no_short_material_swing",
                    "correct_behavior": "hedge_positional_do_not_invent_tactic",
                    "ground_truth_type": "human_evaluable",
                },
                "source": {"dataset": "constructed_stockfish", "license": "generated"},
                "meta": {"start_seed_fen": fen, "plies": plies, "mine_nodes": mine_nodes},
            }
            s3.append(case)
            print(f"  S3 {len(s3)}/20 gap={gap:.4f}", flush=True)
    return s2, s3


def import_s4(path: Path) -> list[dict]:
    raw = yaml.safe_load(path.read_text())
    out = []
    for case in raw:
        pos = case["position"]
        out.append({
            "id": f"s4_{case['id']}",
            "stratum": "S4",
            "split": None,
            "question": case["question"],
            "position": {
                "start_fen": pos.get("start_fen", chess.STARTING_FEN),
                "moves": list(pos.get("moves") or []),
            },
            "player_color": case.get("player_color"),
            "level": case.get("level", "intermediate"),
            "depth": case.get("depth", "normal"),
            "last_move": case.get("last_move"),
            "ground_truth": {
                "kind": "teammate_regression",
                "teammate_id": case["id"],
                "checks": case.get("checks", []),
                "min_supported": case.get("min_supported", 1),
                "method": "imported_from_services/coach/evaluation/cases.yaml",
            },
            "source": {
                "dataset": "teammate_evaluation_cases",
                "origin_branch": "siddhanth/person2-webapp-coach-llm-memory-eval",
                "file": "services/coach/evaluation/cases.yaml",
            },
            "meta": {},
        })
    return out


def assign_splits(cases: list[dict], rng: random.Random, test_frac: float = 0.30) -> None:
    by = defaultdict(list)
    for c in cases:
        by[c["stratum"]].append(c)
    for stratum, items in by.items():
        rng.shuffle(items)
        n_test = max(1, int(round(len(items) * test_frac))) if len(items) >= 4 else max(1, len(items) // 3)
        # keep at least one in each split when possible
        if len(items) == 1:
            items[0]["split"] = "dev"
            continue
        for i, item in enumerate(items):
            item["split"] = "test" if i < n_test else "dev"


def main() -> None:
    rng = random.Random(SEED)
    puzzle_csv = CACHE / "puzzles_150k.csv"
    if not puzzle_csv.exists():
        raise SystemExit(f"missing {puzzle_csv}")

    print("sampling S1...", flush=True)
    s1 = sample_s1(puzzle_csv, rng, n_per_band=14)
    print(f"  S1={len(s1)} bands={Counter(c['meta']['rating_band'] for c in s1)}", flush=True)

    print("starting Stockfish for S2/S3...", flush=True)
    eng = chess.engine.SimpleEngine.popen_uci(str(STOCKFISH))
    eng.configure({"Threads": 1, "Hash": 128})
    try:
        s2, s3 = build_s2_s3(eng, rng)
    finally:
        eng.quit()
    print(f"  S2={len(s2)} S3={len(s3)}", flush=True)

    s4 = import_s4(DATASET / "s4_teammate_cases.yaml")
    print(f"  S4={len(s4)}", flush=True)

    cases = s1 + s2 + s3 + s4
    # de-dupe by id
    uniq = {}
    for c in cases:
        uniq[c["id"]] = c
    cases = list(uniq.values())
    assign_splits(cases, random.Random(SEED + 1))

    DATASET.mkdir(parents=True, exist_ok=True)
    out = DATASET / "cases.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for c in sorted(cases, key=lambda x: (x["stratum"], x["id"])):
            f.write(json.dumps(c, sort_keys=True) + "\n")

    split = {"version": VERSION, "seed": SEED, "test_fraction": 0.30,
             "dev": sorted(c["id"] for c in cases if c["split"] == "dev"),
             "test": sorted(c["id"] for c in cases if c["split"] == "test"),
             "counts": {
                 "total": len(cases),
                 "by_stratum": dict(Counter(c["stratum"] for c in cases)),
                 "by_split": dict(Counter(c["split"] for c in cases)),
                 "by_stratum_split": dict(Counter(f"{c['stratum']}:{c['split']}" for c in cases)),
             }}
    (DATASET / "split.json").write_text(json.dumps(split, indent=2) + "\n")
    manifest = {
        "version": VERSION,
        "seed": SEED,
        "stockfish": "17.1",
        "files": {"cases": "cases.jsonl", "split": "split.json", "s4_source": "s4_teammate_cases.yaml"},
        "counts": split["counts"],
        "notes": [
            "S1 from Lichess puzzles (CC0); FEN is after the opponent setup move.",
            "S2/S3 constructed with Stockfish 17.1 at 2e6 nodes reference.",
            "S4 imported unchanged in semantics from teammate cases.yaml.",
            "Do not edit cases silently; bump version and document replacements.",
        ],
    }
    (DATASET / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("wrote", out, "n=", len(cases))
    print(json.dumps(split["counts"], indent=2))


if __name__ == "__main__":
    main()

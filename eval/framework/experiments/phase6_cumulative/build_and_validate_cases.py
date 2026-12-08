#!/usr/bin/env python3
"""Build and validate the Phase 6 cumulative C vs D 24-case benchmark.

Freezes cases BEFORE answer generation. Uses python-chess + Stockfish.
Source definitions: cases_source.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "services" / "chess-engine"))

import chess  # noqa: E402
from chess_service.config import Settings  # noqa: E402
from chess_service.engine.budgets import from_contract  # noqa: E402
from chess_service.engine.pool import EnginePool  # noqa: E402
from chess_service.engine.search import _request  # noqa: E402

OUT = Path(__file__).resolve().parent
FORBIDDEN = set(json.loads((OUT / "forbidden_fens.json").read_text())["fens"])
RAW_CASES: list[dict] = json.loads((OUT / "cases_source.json").read_text())["cases"]


def fen_key(fen: str) -> str:
    parts = fen.split()
    return " ".join(parts[:4]) if len(parts) >= 4 else fen


def search(pool: EnginePool, board: chess.Board, nodes: int = 200_000, multipv: int = 3, root_moves=None):
    limit, _ = from_contract({"nodes": nodes})
    roots = None if root_moves is None else [m.uci() if isinstance(m, chess.Move) else m for m in root_moves]
    return pool.search(_request(board, limit, multipv=multipv, root_moves=roots))


def main():
    settings = Settings.from_env()
    pool = EnginePool(
        settings.stockfish_path,
        size=1,
        threads=settings.engine_threads,
        hash_mb=settings.engine_hash_mb,
        hard_timeout_s=settings.engine_hard_timeout_s,
        cache_size=settings.engine_cache_size,
    )
    pool.start()
    locked = []
    leaks = []
    failures = []
    try:
        for raw in RAW_CASES:
            try:
                board0 = chess.Board(raw["start_fen"])
            except Exception as exc:
                failures.append({"id": raw["id"], "error": f"bad start fen: {exc}"})
                continue
            moves = list(raw.get("moves") or [])
            b = board0.copy()
            bad = False
            for u in moves:
                m = chess.Move.from_uci(u)
                if m not in b.legal_moves:
                    failures.append({"id": raw["id"], "error": f"illegal move {u} in sequence"})
                    bad = True
                    break
                b.push(m)
            if bad:
                continue

            pos_fen = b.fen()
            key = fen_key(pos_fen)
            start_key = fen_key(raw["start_fen"])
            if key in FORBIDDEN or start_key in FORBIDDEN:
                leaks.append({"id": raw["id"], "fen_key": key, "start_key": start_key})

            for opt in ("candidate_move", "comparison_move", "reviewed_move"):
                if not raw.get(opt):
                    continue
                m = chess.Move.from_uci(raw[opt])
                if opt == "reviewed_move":
                    parent = chess.Board(raw["start_fen"])
                    for u in moves[:-1]:
                        parent.push_uci(u)
                    if m not in parent.legal_moves:
                        failures.append({"id": raw["id"], "error": f"{opt} illegal: {raw[opt]}"})
                elif m not in b.legal_moves:
                    failures.append({"id": raw["id"], "error": f"{opt} illegal: {raw[opt]}"})

            ref = search(pool, b, nodes=150_000, multipv=3)
            lines = []
            for i, line in enumerate(ref.lines[:3], start=1):
                pv = [x.uci() for x in line.pv[:8]]
                lines.append(
                    {
                        "rank": i,
                        "uci": line.pv[0].uci() if line.pv else None,
                        "san": b.san(line.pv[0]) if line.pv else None,
                        "score": {"type": line.score_white.type, "value": line.score_white.value, "pov": "white"}
                        if hasattr(line.score_white, "type")
                        else line.score_white,
                        "pv_uci": pv,
                    }
                )

            reviewed = None
            if raw.get("reviewed_move") and moves:
                parent = chess.Board(raw["start_fen"])
                for u in moves[:-1]:
                    parent.push_uci(u)
                rm = chess.Move.from_uci(raw["reviewed_move"])
                rref = search(pool, parent, nodes=120_000, multipv=1)
                best = rref.lines[0].pv[0].uci() if rref.lines and rref.lines[0].pv else None
                rr = search(pool, parent, nodes=120_000, multipv=1, root_moves=[rm])
                sc = rr.lines[0].score_white if rr.lines else None
                reviewed = {
                    "uci": rm.uci(),
                    "san": parent.san(rm),
                    "score": {"type": sc.type, "value": sc.value, "pov": "white"} if sc is not None and hasattr(sc, "type") else sc,
                    "best_uci": best,
                    "best_san": parent.san(chess.Move.from_uci(best)) if best else None,
                }

            case = {
                "id": raw["id"],
                "dataset_version": "phase6_cumulative_cd_v1",
                "dataset_role": "CUMULATIVE_EVAL_HOLD",
                "learning_eligible": False,
                "category": raw["category"],
                "control": raw["control"],
                "level": raw["level"],
                "player_color": "white" if b.turn == chess.WHITE else "black",
                "position": {"start_fen": raw["start_fen"], "moves": moves},
                "question": raw["question"],
                "reviewed_move": raw.get("reviewed_move"),
                "candidate_move": raw.get("candidate_move"),
                "comparison_move": raw.get("comparison_move"),
                "acceptable_conclusions": raw.get("acceptable") or [],
                "unacceptable_assertions": raw.get("unacceptable") or [],
                "reference": {
                    "fen": pos_fen,
                    "engine": {"name": "Stockfish", "version": "17.1", "nodes": 150000},
                    "multipv": lines,
                    "reviewed_move_analysis": reviewed,
                },
                "leak_flag": key in FORBIDDEN or start_key in FORBIDDEN,
            }
            locked.append(case)
    finally:
        pool.stop()

    cats = Counter(c["category"] for c in locked)
    leak_ids = [c["id"] for c in locked if c.get("leak_flag")]
    # Serialize scores that may be dataclasses
    def _jsonable(o):
        if hasattr(o, "__dict__") and not isinstance(o, (str, int, float, bool, type(None))):
            try:
                return {k: _jsonable(v) for k, v in vars(o).items() if not k.startswith("_")}
            except TypeError:
                return str(o)
        if isinstance(o, dict):
            return {k: _jsonable(v) for k, v in o.items()}
        if isinstance(o, list):
            return [_jsonable(v) for v in o]
        return o

    payload = {
        "schema": "phase6_cumulative_cases_v1",
        "n": len(locked),
        "categories": dict(cats),
        "failures": failures,
        "leaks": leaks,
        "leak_ids_in_locked": leak_ids,
        "cases": _jsonable(locked),
    }
    (OUT / "cases_validated.json").write_text(json.dumps(payload, indent=2) + "\n")
    with (OUT / "cases.jsonl").open("w") as fh:
        for c in _jsonable(locked):
            fh.write(json.dumps(c) + "\n")
    digest = hashlib.sha256((OUT / "cases.jsonl").read_bytes()).hexdigest()
    manifest = {
        "dataset_version": "phase6_cumulative_cd_v1",
        "n": len(locked),
        "categories": dict(cats),
        "cases_sha256": digest,
        "failures": failures,
        "leak_ids": leak_ids,
        "status": "FROZEN_PENDING_LEAK_CLEAR" if leak_ids or failures else "FROZEN",
        "note": "Locked before System C/D answer generation. learning_eligible=false.",
    }
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

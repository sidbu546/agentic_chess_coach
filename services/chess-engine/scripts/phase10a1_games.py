"""Compare material screens on identical development game evidence. Run from service root."""
import json
import subprocess
import sys
import time
import types
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from phase9b1_diagnostics import GAMES
from chess_service.api.app import _build_pool
from chess_service.config import Settings
from chess_service.game_analysis import classify
from chess_service.game_analysis.config import AnalysisConfig
from chess_service.game_analysis.document import build_game_document
from chess_service.game_analysis.pipeline import run_pipeline
from chess_service.game_analysis.report import build_boards_for_plies

BASE = "d3e9c44da5d6282714f0e9f64b601c08f2fa81d5"
OLD_PATH = "services/chess-engine/chess_service/game_analysis/sacrifice.py"


def baseline():
    src = subprocess.check_output(["git", "show", f"{BASE}:{OLD_PATH}"], text=True)
    ns = {"__package__": "chess_service.game_analysis"}
    exec(compile(src, OLD_PATH, "exec"), ns)
    def old(board, move, *, played_score, best_score, budget=None):
        return ns["screen_sacrifice"](board, move, played_score=played_score, best_score=best_score)
    return old


def timed_screen(fn, rows):
    def measured(*args, **kwargs):
        start = time.perf_counter_ns()
        out = fn(*args, **kwargs)
        rows.append((time.perf_counter_ns() - start, out))
        return out
    return measured


PHASE10A1 = "c9836d8f0c0234a7f682b02138a63df7e6d06d67"


def previous_classifier():
    key = "chess_service.game_analysis._phase10a1"
    mod = types.ModuleType(key)
    sys.modules[key] = mod
    mod.__package__ = "chess_service.game_analysis"
    path = "services/chess-engine/chess_service/game_analysis/classify.py"
    src = subprocess.check_output(["git","show",f"{PHASE10A1}:{path}"],text=True)
    exec(compile(src,path,"exec"),mod.__dict__)
    return mod


def main():
    # Replay the historical v1.1 classifier even on later methodology branches.
    from chess_service.game_analysis import pipeline
    classify = previous_classifier()
    old, new = baseline(), classify.screen_sacrifice
    config = AnalysisConfig(stage1_depth=8, stage2_depth=10, stage2_max_positions=4)
    for name, game in GAMES.items():
        moves = game["pgn"].split("]\n")[-1]
        doc = build_game_document({"pgn": moves})
        data = {"game": name, "plies": doc.move_count()}
        for method, fn in (("old", old), ("new", new)):
            pool = _build_pool(Settings.from_env())
            if pool is None:
                raise RuntimeError("Stockfish required")
            try:
                with patch.object(pool._worker, "search", wraps=pool._worker.search) as physical:
                    for temperature in ("cold", "warm"):
                        before = physical.call_count
                        with patch.object(pipeline, "classify_game", classify.classify_game), patch.object(classify, "screen_sacrifice", fn):
                            start = time.perf_counter()
                            result = run_pipeline(doc, pool, config)
                            data[f"{temperature}_{method}"] = {
                                "s": round(time.perf_counter()-start, 4),
                                "uci": physical.call_count-before}
            finally:
                pool.stop()
        # Score both against the same final evidence regardless of cold engine variation.
        boards = build_boards_for_plies(doc, result.plies)
        for label, fn in (("old", old), ("new", new)):
            rows = []
            with patch.object(classify, "screen_sacrifice", timed_screen(fn, rows)):
                classes = classify.classify_game(result.plies, boards=boards)
            data[label] = {
                "candidate_plies": [p for p,c in classes.items() if (c.sacrifice or {}).get("candidate")],
                "brilliant_plies": [p for p,c in classes.items() if c.primary == "brilliant"],
                "screen_ms": round(sum(t for t,_ in rows)/1e6, 3)}
        data["unresolved"] = [p for p,c in classes.items() if (c.sacrifice or {}).get("status") == "unresolved"]
        # Also audit the raw material signal before objective move-quality gates.
        for label, fn in (("old", old), ("new", new)):
            raw = []
            for ply, ev in result.plies.items():
                if ev.played_move_uci:
                    board = boards[ply]
                    outcome = fn(board, board.parse_uci(ev.played_move_uci), best_score=None, played_score=None)
                    raw.append((ply, outcome))
            data[label]["raw_material_plies"] = [p for p,o in raw if o["candidate"]]
            data[label]["raw_unresolved"] = [p for p,o in raw if o.get("status") == "unresolved"]
        data["screen_evidence"] = [
            [p, ev.played_move_san, classes[p].sacrifice] for p,ev in result.plies.items()
            if p in data["old"]["candidate_plies"] or p in data["new"]["candidate_plies"]]
        print(json.dumps(data), flush=True)


if __name__ == "__main__":
    main()

"""Measure fixed independent development controls without running any UCI search."""
import json
import math
import statistics
import time
from pathlib import Path

import chess

from phase10a1_games import baseline
from chess_service.game_analysis.sacrifice import screen_sacrifice
from chess_service.rules.exchange import evaluate_exchange
from chess_service.rules.material import balance

FIXTURES = Path(__file__).resolve().parents[1] / "tests/game_analysis/exchange_dev.json"


def main():
    old = baseline()
    cases = json.loads(FIXTURES.read_text())
    samples = {"old_screen": [], "new_screen": [], "core": []}
    rows = []
    for case in cases:
        board = chess.Board(case["fen"])
        move = board.parse_san(case["move"])
        after = board.copy()
        after.push(move)
        target = chess.parse_square(case["target"])
        for _ in range(51):
            for label, run in (
                ("old_screen", lambda: old(board, move, played_score=None, best_score=None)),
                ("new_screen", lambda: screen_sacrifice(board, move, played_score=None, best_score=None)),
                ("core", lambda: evaluate_exchange(after, target)),
            ):
                start = time.perf_counter_ns()
                result = run()
                elapsed = (time.perf_counter_ns() - start)/1000
                if _:
                    samples[label].append(elapsed)
                if label == "old_screen":
                    previous = result
                elif label == "new_screen":
                    current = result
        sign = 1 if board.turn else -1
        rows.append(dict(name=case["name"], expected=case["expected_net_cp"],
                         actual=None if result.balance_cp is None else result.balance_cp - sign*balance(board),
                         old=previous["candidate"], new=current["candidate"], expected_candidate=case["new_candidate"],
                         status=result.status, screen_status=current["status"], nodes=result.nodes, depth=result.depth,
                         captures=result.legal_capture_edges, queries=result.capture_queries,
                         exhausted=result.budget_exhausted, witness=after.variation_san(map(chess.Move.from_uci, result.witness))))
    timing = {label: {"samples":len(xs), "median_us":statistics.median(xs),
                      "p95_us":sorted(xs)[math.ceil(.95*len(xs))-1], "max_us":max(xs)}
              for label,xs in samples.items()}
    print(json.dumps(dict(rows=rows, timing=timing), indent=2))


if __name__ == "__main__":
    main()

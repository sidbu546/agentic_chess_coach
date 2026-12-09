import json
from pathlib import Path

import chess
import pytest

from chess_service.game_analysis.sacrifice import screen_sacrifice
from chess_service.rules.exchange import ExchangeBudget

CASES = json.loads(Path(__file__).with_name("exchange_dev.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_sacrifice_gate(case):
    board = chess.Board(case["fen"])
    result = screen_sacrifice(board, board.parse_san(case["move"]), best_score=None, played_score=None)
    assert result["candidate"] == case["new_candidate"]
    if result["candidate"]:
        assert result["status"] == "established_local"
        assert result["eligible_brilliant_material"]


def test_exhausted_game_budget_withholds_candidate():
    board = chess.Board("7k/8/2p5/8/8/8/8/K2R4 w - - 0 1")
    result = screen_sacrifice(board, board.parse_san("Rd5"), best_score=None, played_score=None,
                              budget=ExchangeBudget(0))
    assert result["status"] == "unresolved" and not result["candidate"]
    assert result["exchanges"][0]["after"]["budget_exhausted"]

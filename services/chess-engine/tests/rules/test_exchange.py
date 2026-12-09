"""Independent local minimax oracle and development controls, separate from formal eval."""
import json
import random
from pathlib import Path

import chess
import pytest

from chess_service.rules.exchange import ExchangeBudget, ExchangeLimits, evaluate_exchange
from chess_service.rules.material import balance

CASES = json.loads((Path(__file__).parents[1] / "game_analysis/exchange_dev.json").read_text())


def reference(board, target, owner, depth=0):
    """Slow exhaustive copy-per-child oracle using the full legal move list."""
    value = balance(board) * (1 if owner else -1)
    options, outside = [], []
    for move in board.legal_moves:
        captured = move.to_square
        if board.is_en_passant(move):
            captured += -8 if board.turn else 8
        if board.is_capture(move) and captured == target:
            options.append(move)
        else:
            outside.append(move)
    if not options:
        return None if depth and board.is_check() and outside else value
    if board.is_check() and any(board.is_capture(m) or m.promotion for m in outside):
        return None
    scores = [value] if outside else []
    for move in options:
        child = board.copy(stack=False)
        child.push(move)
        score = reference(child, move.to_square, owner, depth+1)
        if score is None:
            return None
        scores.append(score)
    return (max if board.turn == owner else min)(scores)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_material_outcome(case):
    board = chess.Board(case["fen"])
    assert board.is_valid()
    owner = board.turn
    before = balance(board) * (1 if owner else -1)
    board.push_san(case["move"])
    target = chess.parse_square(case["target"])
    history = board.move_stack.copy()
    result = evaluate_exchange(board, target)
    assert result.fen == board.fen() and board.move_stack == history
    expected = case["expected_net_cp"]
    assert result.balance_cp == (None if expected is None else before + expected)
    assert result.balance_cp == reference(board, target, owner)
    if expected is None:
        assert result.status == "unresolved"
    else:
        assert result.status == "exact_local"
        for uci, nominal in zip(result.witness, result.witness_balances_cp, strict=True):
            board.push_uci(uci)
            assert nominal == balance(board) * (1 if owner else -1)
        assert balance(board) * (1 if owner else -1) == result.balance_cp


def test_alternatives_xrays_and_pins():
    for name, count in (("pinned", 0), ("two_acceptors", 2), ("capture_with_promotion", 4)):
        case = next(c for c in CASES if c["name"] == name)
        board = chess.Board(case["fen"])
        board.push_san(case["move"])
        assert len(evaluate_exchange(board, chess.parse_square(case["target"])).legal_acceptances) == count


@pytest.mark.parametrize("limits", [ExchangeLimits(nodes=1), ExchangeLimits(branches=1), ExchangeLimits(depth=0)])
def test_budget_cannot_verify_partial_exchange(limits):
    board = chess.Board("7k/8/2p1p3/3R4/8/8/8/K7 b - - 0 1")
    result = evaluate_exchange(board, chess.D5, limits=limits)
    assert result.status == "incomplete" and result.budget_exhausted
    assert result.balance_cp is None and not result.witness
    assert board.fen() == result.fen


def test_no_kings_and_no_invented_capture_list_when_budget_empty():
    board = chess.Board()
    assert evaluate_exchange(board, chess.E8).status == "unsupported"
    result = evaluate_exchange(board, chess.E7, budget=ExchangeBudget(0))
    assert result.legal_acceptances is None and result.nodes == 0


def test_generated_positions_against_exhaustive_oracle():
    rng = random.Random(1001)
    board = chess.Board()
    compared = 0
    for _ in range(200):
        if board.is_game_over():
            board.reset()
        board.push(rng.choice(sorted(board.legal_moves, key=lambda m: m.uci())))
        for square in chess.scan_forward(board.occupied_co[not board.turn] & ~board.kings):
            if not board.is_attacked_by(board.turn, square):
                continue
            score = reference(board, square, not board.turn)
            result = evaluate_exchange(board, square)
            if score is not None:
                assert result.balance_cp == score
                compared += 1
    assert compared >= 100


def test_poisoned_acceptance_and_cross_square_recovery_are_separate():
    for name, continuation in (("morphy_opera30", ["Nxb8", "Rd8#"]),
                               ("cross_square_recovery", ["cxd5", "Bxg7"])):
        case = next(c for c in CASES if c["name"] == name)
        board = chess.Board(case["fen"])
        board.push_san(case["move"])
        target = chess.parse_square(case["target"])
        result = evaluate_exchange(board, target)
        for san in continuation:
            board.push_san(san)
        if name == "morphy_opera30":
            assert board.is_checkmate()
        else:
            assert balance(board) - result.balance_cp == 900


def test_check_forces_acceptance_and_exposes_counterplay_outside_scope():
    case = next(c for c in CASES if c["name"] == "morphy_opera30")
    board = chess.Board(case["fen"])
    board.push_san(case["move"])
    assert len(list(board.legal_moves)) == 1
    result = evaluate_exchange(board, chess.B8)
    assert result.legal_acceptances == ["d7b8"] and result.witness == ("d7b8",)


def test_decline_has_a_real_alternative_and_decline_can_win_material_minimax():
    case = next(c for c in CASES if c["name"] == "decline_better")
    board = chess.Board(case["fen"])
    board.push_san(case["move"])
    result = evaluate_exchange(board, chess.E4)
    assert result.legal_acceptances and not result.witness
    assert result.balance_cp == result.start_balance_cp
    assert any(m.to_square != chess.E4 for m in board.legal_moves)

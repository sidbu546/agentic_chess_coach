"""Legal same-square material minimax. Scores are inventory, in the target owner's POV.

Stopping with a legal off-target move ends the local model at current inventory.
Off-target check evasions that require material changes are outside this model.
No engine, evaluation of compensation, or assertion about play elsewhere.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess

from .material import NOMINAL_VALUE, balance


@dataclass(frozen=True)
class ExchangeLimits:
    nodes: int = 96
    depth: int = 10
    branches: int = 8


@dataclass
class ExchangeBudget:
    """Shared across targets and comparison positions in one game review."""
    remaining: int = 16_384


@dataclass
class ExchangeResult:
    fen: str
    target: str
    owner: str
    start_balance_cp: int
    scope: str = "legal_target_exchanges"
    status: str = "exact_local"
    reason: str = "resolved"
    legal_acceptances: list[str] | None = None
    balance_cp: int | None = None
    witness: tuple[str, ...] = ()
    nodes: int = 0
    depth: int = 0
    capture_queries: int = 0
    legal_capture_edges: int = 0
    witness_balances_cp: tuple[int, ...] = ()
    budget_exhausted: bool = False


class _Incomplete(Exception):
    pass


def evaluate_exchange(board: chess.Board, target: chess.Square, *,
                      limits: ExchangeLimits = ExchangeLimits(),
                      budget: ExchangeBudget | None = None) -> ExchangeResult:
    """Evaluate an enemy target with the real side to move. Restore board on every exit.

    Witness starts at result.fen. En passant follows the capturing pawn to its
    landing square. A decline ends the witness before the off-target action.
    """
    owner = not board.turn
    sign = 1 if owner else -1
    start = sign * balance(board)
    result = ExchangeResult(board.fen(), chess.square_name(target), chess.COLOR_NAMES[owner], start)
    piece = board.piece_at(target)
    if not piece or piece.color != owner or piece.piece_type == chess.KING:
        result.status, result.reason = "unsupported", "no_enemy_nonking_target"
        return result

    def visit(square: int, depth: int, alpha: float, beta: float) -> tuple[int, tuple[str, ...]]:
        if result.nodes >= limits.nodes or (budget is not None and budget.remaining <= 0):
            raise _Incomplete("node_limit")
        result.nodes += 1
        result.depth = max(depth, result.depth)
        if budget is not None:
            budget.remaining -= 1
        value = sign * balance(board)
        captures = list(board.generate_legal_captures(to_mask=chess.BB_SQUARES[square]))
        if board.ep_square is not None and square == board.ep_square + (-8 if board.turn else 8):
            captures.extend(board.generate_legal_ep())
        captures.sort(key=lambda m: (NOMINAL_VALUE[board.piece_type_at(m.from_square)], m.uci()))
        result.capture_queries += 1
        result.legal_capture_edges += len(captures)
        if not depth:
            result.legal_acceptances = [m.uci() for m in captures]
        if not captures:
            if depth and board.is_check() and any(board.legal_moves):
                raise _Incomplete("off_target_check_evasion")
            if not depth:
                result.reason = "no_legal_acceptance"
            return value, ()
        if depth >= limits.depth or len(captures) > limits.branches:
            raise _Incomplete("depth_limit" if depth >= limits.depth else "branch_limit")

        # Declining is available only when an actual legal alternative exists.
        # In check, a material-changing evasion cannot be valued as stand pat.
        if board.is_check():
            outside = [m for m in board.legal_moves if m not in captures]
            if any(board.is_capture(m) or m.promotion for m in outside):
                raise _Incomplete("off_target_check_evasion")
            can_stop = bool(outside)
        else:
            can_stop = any(m not in captures for m in board.legal_moves)
        maximize = board.turn == owner
        best = value if can_stop else None
        line = ()
        for move in captures:
            board.push(move)
            try:
                score, tail = visit(move.to_square, depth + 1, alpha, beta)
            finally:
                board.pop()
            if best is None or (score > best if maximize else score < best) or (score == best and not line):
                best, line = score, (move.uci(), *tail)
            if maximize:
                alpha = max(alpha, best)
            else:
                beta = min(beta, best)
            if alpha >= beta:
                break
        return best, line

    try:
        result.balance_cp, result.witness = visit(target, 0, float("-inf"), float("inf"))
        balances = []
        try:
            for uci in result.witness:
                board.push(chess.Move.from_uci(uci))
                balances.append(sign * balance(board))
        finally:
            for _ in balances:
                board.pop()
        result.witness_balances_cp = tuple(balances)
    except _Incomplete as exc:
        result.reason = str(exc)
        result.budget_exhausted = result.reason.endswith("_limit")
        result.status = "incomplete" if result.budget_exhausted else "unresolved"
    return result

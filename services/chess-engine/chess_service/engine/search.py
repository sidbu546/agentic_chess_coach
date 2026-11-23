"""High-level search helpers shared by analyze, compare and verify."""
from __future__ import annotations

import chess

from .budgets import from_contract
from .pool import EnginePool
from .types import LimitSpec, SearchRequest, SearchResult
from .window import analysis_window


def _request(
    board: chess.Board,
    limit: LimitSpec,
    multipv: int,
    root_moves: list[str] | None = None,
) -> SearchRequest:
    window = analysis_window(board)
    roots = None if root_moves is None else tuple(root_moves)
    return SearchRequest(
        window_fen=window.fen,
        moves=window.moves,
        limit=limit,
        multipv=multipv,
        root_moves=roots,
    )


def analyse(
    pool: EnginePool,
    board: chess.Board,
    limits: dict | None,
    *,
    multipv: int | None = None,
) -> SearchResult:
    limit, default_multipv = from_contract(limits)
    return pool.search(_request(board, limit, multipv if multipv is not None else default_multipv))


def discover_best(pool: EnginePool, board: chess.Board, limits: dict | None) -> SearchResult:
    """Unrestricted MultiPV=1 search used to name the engine's best move."""
    limit, _ = from_contract(limits)
    return pool.search(_request(board, limit, multipv=1))


def compare_at_root(
    pool: EnginePool,
    board: chess.Board,
    moves: list[str],
    limits: dict | None,
) -> tuple[SearchResult, SearchResult]:
    """Discovery + one root-restricted search over best ∪ requested moves.

    Returns (discovery, restricted). Every score that compare/verify use for
    relative judgements should come from `restricted` so the two endpoints cannot
    disagree by using different evaluation paths.
    """
    discovery = discover_best(pool, board, limits)
    if not discovery.lines:
        return discovery, discovery
    best_uci = discovery.lines[0].pv[0].uci()
    union = []
    seen = set()
    for uci in [best_uci, *moves]:
        if uci not in seen:
            seen.add(uci)
            union.append(uci)
    limit, _ = from_contract(limits)
    restricted = pool.search(_request(board, limit, multipv=len(union), root_moves=union))
    return discovery, restricted


def line_for_move(result: SearchResult, uci: str):
    for line in result.lines:
        if line.pv and line.pv[0].uci() == uci:
            return line
    return None

"""POST /v1/compare: compare candidate moves under one root-restricted search."""
from __future__ import annotations

import chess

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..engine.search import compare_at_root, line_for_move
from ..engine.types import EngineTimeout, EngineUnavailable, SearchLine
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..rules.board import is_legal, parse_uci
from . import contract_v02 as wire
from .boards import board_from_ref
from .scoring import candidate_from_line, line_differences, mover_cp, pv_moves


def compare(request: dict, pool: EnginePool | None) -> dict:
    board = board_from_ref(request["position"])
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot compare moves: the game is over.")
    for uci in request["moves"]:
        if not is_legal(board, parse_uci(uci)):
            raise ContractError(
                "invalid_request",
                f"{uci} is not legal here; use /v1/move to check legality first.",
                details={"move": uci},
            )
    if pool is None:
        raise engine_unavailable()

    try:
        discovery, restricted = compare_at_root(pool, board, request["moves"], request.get("limits"))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc

    if not discovery.lines:
        raise engine_unavailable("engine returned no lines")

    best_line = discovery.lines[0]
    best = candidate_from_line(board, best_line)
    best_uci = best_line.pv[0].uci()
    # Relative judgements use the restricted search only.
    restricted_best = line_for_move(restricted, best_uci) or best_line
    best_cp = mover_cp(restricted_best.score_white, board.turn == chess.WHITE)

    lines = []
    for uci in request["moves"]:
        move = chess.Move.from_uci(uci)
        after = board.copy()
        after.push(move)
        if after.is_game_over():
            pv = [move]
            score = (
                {"type": "mate", "value": 1 if board.turn == chess.WHITE else -1, "pov": "white"}
                if after.is_checkmate()
                else {"type": "cp", "value": 0, "pov": "white"}
            )
        else:
            found = line_for_move(restricted, uci)
            if found is None:
                # Move was in the root set but Stockfish omitted it (rare). Fall back to discovery
                # when it is the best move; otherwise treat as unavailable.
                if uci == best_uci:
                    found = best_line
                else:
                    raise engine_unavailable(f"engine returned no line for {uci}")
            pv = list(found.pv)
            score = found.score_white
        line_cp = mover_cp(score, board.turn == chess.WHITE)
        is_best = uci == best_uci
        lines.append({
            "move": wire.move(board, move),
            "score": score,
            "pv": pv_moves(board, pv),
            "loss_cp": 0 if is_best else max(0, best_cp - line_cp),
            "is_best": is_best,
            "differences": line_differences(board, pv, score),
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "position": wire.position(board),
        "best": best,
        "lines": lines,
    }

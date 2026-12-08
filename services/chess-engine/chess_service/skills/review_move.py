"""ReviewMoveSkill: same-search comparison + ε/δ gates + V1 anchors + light forcedness."""
from __future__ import annotations

from uuid import uuid4

import chess

from ..engine.budgets import named
from ..engine.pool import EnginePool
from ..engine.search import _request, line_for_move
from ..engine.types import EngineTimeout, EngineUnavailable, SearchResult
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..handlers.scoring import pv_moves
from ..rules.board import is_legal, parse_uci
from ..rules.status import game_status
from . import policy
from .anchor import confirm_anchor_with_research, find_anchor
from .forcedness import classify_reply_forcedness


def _meta(result: SearchResult, role: str, *, multipv: int, root_moves: list[str] | None = None) -> dict:
    out = {
        "id": result.id,
        "role": role,
        "engine": result.engine.as_wire(),
        "budget_name": policy.BUDGET_NAME,
        "nodes": result.nodes,
        "depth": result.depth,
        "time_ms": result.time_ms,
        "multipv": multipv,
        "truncated": result.truncated,
        "from_cache": result.from_cache,
    }
    if root_moves is not None:
        out["root_moves"] = root_moves
    return out


def _search(pool: EnginePool, board: chess.Board, limit, *, multipv: int, root_moves=None) -> SearchResult:
    try:
        return pool.search(_request(board, limit, multipv=multipv, root_moves=root_moves))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc


def review_move(board: chess.Board, move_uci: str, pool: EnginePool) -> dict:
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot review a move: the game is over.")
    move = parse_uci(move_uci)
    if not is_legal(board, move):
        raise ContractError(
            "invalid_request",
            f"{move_uci} is not legal here; use /v1/move to check legality first.",
            details={"move": move_uci},
        )

    limit = named("review_move")
    searches: list[dict] = []
    mover_is_white = board.turn == chess.WHITE

    discovery = _search(pool, board, limit, multipv=1)
    if not discovery.lines:
        raise engine_unavailable("engine returned no lines")
    searches.append(_meta(discovery, "discovery", multipv=1))

    best_move = discovery.lines[0].pv[0]
    best_uci = best_move.uci()
    reviewed_is_best = best_uci == move_uci

    anchor = None
    refutation = None
    forcedness = "UNKNOWN"
    mode = "NONE"
    gap = 0.0

    if reviewed_is_best:
        best_score = discovery.lines[0].score_white
        reviewed_score = best_score
        verdict = "BEST"
        mode = "NONE"
    else:
        union = [best_uci, move_uci]
        restricted = _search(pool, board, limit, multipv=2, root_moves=union)
        searches.append(_meta(restricted, "comparison", multipv=2, root_moves=union))

        best_line = line_for_move(restricted, best_uci) or discovery.lines[0]
        best_score = best_line.score_white
        reviewed_line = line_for_move(restricted, move_uci)

        after = board.copy()
        after.push(move)

        if reviewed_line is not None:
            reviewed_score = reviewed_line.score_white
            reviewed_pv = list(reviewed_line.pv)
        elif after.is_game_over():
            if after.is_checkmate():
                reviewed_score = {
                    "type": "mate",
                    "value": 1 if board.turn == chess.WHITE else -1,
                    "pov": "white",
                }
            else:
                reviewed_score = {"type": "cp", "value": 0, "pov": "white"}
            reviewed_pv = [move]
        else:
            child = _search(pool, after, limit, multipv=1)
            searches.append(_meta(child, "refutation", multipv=1))
            if not child.lines:
                raise engine_unavailable(f"engine returned no line for {move_uci}")
            # Child score is White POV after the move; use it directly for gap vs best at root.
            # For relative gap we need both scores from the same restricted search when possible;
            # here Stockfish omitted the move — use discovery best vs child evaluation carefully.
            reviewed_score = child.lines[0].score_white
            reviewed_pv = [move, *list(child.lines[0].pv)]

        gap = max(0.0, policy.expected_gap(best_score, reviewed_score, mover_is_white))
        verdict, mode = policy.classify_gap(gap, reviewed_is_best=False)

        if verdict == "MEANINGFULLY_WORSE":
            hit = find_anchor(board, reviewed_pv, best_score, reviewed_score)
            if hit is not None:
                ok, confirm = confirm_anchor_with_research(pool, board, reviewed_pv, hit, limit)
                if confirm is not None:
                    searches.append(_meta(confirm, "refutation", multipv=1))
                if ok:
                    mode = "CONCRETE"
                    anchor = {
                        "id": f"anc_{uuid4().hex[:10]}",
                        "kind": hit.kind,
                        "at_ply": hit.at_ply,
                        "summary": hit.summary,
                    }
                else:
                    mode = "GRADUAL"
            else:
                mode = "GRADUAL"

            refutation = pv_moves(board, reviewed_pv[:8])
            forcedness, forced_result = classify_reply_forcedness(pool, after, limit)
            if forced_result is not None:
                n_legal = len(list(after.legal_moves))
                searches.append(_meta(forced_result, "forcedness", multipv=min(2, max(1, n_legal))))

    return {
        "reviewed_move": wire.move(board, move),
        "best_move": wire.move(board, best_move),
        "verdict": verdict,
        "gap": {
            "expected_delta": round(gap, 6),
            "epsilon": policy.EPSILON,
            "delta": policy.DELTA,
            "best_score": best_score,
            "reviewed_score": reviewed_score,
        },
        "explanation": {"mode": mode, "anchor": anchor},
        "refutation_line": refutation,
        "forcedness": forcedness,
        "searches": searches,
        "policy": policy.policy_block(),
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
    }

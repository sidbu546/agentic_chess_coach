"""Convert internal search results into v0.2 wire shapes."""
from __future__ import annotations

import chess

from ..engine.types import SearchLine, SearchResult
from . import contract_v02 as wire

# Contract: mate scores count as 10000 cp when computing loss_cp.
MATE_CP = 10000


def mover_cp(score: dict, mover_is_white: bool) -> int:
    if score["type"] == "mate":
        value = MATE_CP if score["value"] > 0 else -MATE_CP
    else:
        value = score["value"]
    return value if mover_is_white else -value


def pv_moves(board: chess.Board, moves: list[chess.Move] | tuple[chess.Move, ...]) -> list[dict]:
    cursor = board.copy()
    out = []
    for move in moves:
        out.append(wire.move(cursor, move))
        cursor.push(move)
    return out


def candidate_from_line(board: chess.Board, line: SearchLine) -> dict:
    pv = pv_moves(board, line.pv)
    return {
        "rank": line.rank,
        "move": pv[0],
        "score": line.score_white,
        "pv": pv,
        "depth": line.depth,
    }


def analysis_block(result: SearchResult, multipv: int, board: chess.Board) -> dict:
    return {
        "engine": result.engine.as_wire(),
        "depth": result.depth,
        "nodes": result.nodes,
        "time_ms": result.time_ms,
        "multipv": multipv,
        "candidates": [candidate_from_line(board, line) for line in result.lines],
    }


def _fact_key(fact: dict) -> str:
    import json
    return json.dumps(fact, sort_keys=True)


def line_differences(board: chess.Board, pv: list[chess.Move], score: dict) -> list[dict]:
    """Structured differences between the root and a candidate line (contract Difference)."""
    from ..rules import material
    diffs = []
    after = board.copy()
    after.push(pv[0])
    before_f = {_fact_key(f): f for f in wire.facts(board)}
    after_f = {_fact_key(f): f for f in wire.facts(after)}
    for key in sorted(after_f.keys() - before_f.keys()):
        diffs.append({"kind": "fact_created", "at_ply": 1, "fact": after_f[key]})
    for key in sorted(before_f.keys() - after_f.keys()):
        diffs.append({"kind": "fact_removed", "at_ply": 1, "fact": before_f[key]})
    end = board.copy()
    for move in pv:
        end.push(move)
    balance_before = material.balance(board)
    balance_after = material.balance(end)
    if balance_before != balance_after:
        diffs.append({"kind": "material", "balance_cp_before": balance_before,
                      "balance_cp_after": balance_after, "after_plies": len(pv)})
    if score["type"] == "mate":
        diffs.append({"kind": "mate", "in_moves": abs(score["value"]),
                      "winner": "white" if score["value"] > 0 else "black"})
    return diffs

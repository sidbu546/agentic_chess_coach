"""POST /v1/game: parse a PGN into a move tree."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..errors import ContractError
from ..rules.pgn import InvalidPgn, MoveNode, ParsedGame, parse_pgn


def _node(parsed: ParsedGame, node: MoveNode) -> dict:
    return {
        "id": node.id, "parent_id": node.parent_id, "ply": node.ply,
        "move": {"uci": node.move.uci(), "san": node.san},
        "fen_after": node.fen_after,
        "position": {"start_fen": parsed.start_fen, "moves": list(node.history)},
        "is_mainline": node.is_mainline, "children": list(node.children),
        "comment": node.comment, "nags": list(node.nags),
    }


def game(request: dict) -> dict:
    try:
        parsed = parse_pgn(request["pgn"])
    except InvalidPgn as exc:
        raise ContractError("invalid_pgn", str(exc)) from exc
    return {
        "schema_version": SCHEMA_VERSION, "headers": parsed.headers, "start_fen": parsed.start_fen,
        "result": parsed.result, "nodes": [_node(parsed, node) for node in parsed.nodes],
        "mainline": parsed.mainline,
    }

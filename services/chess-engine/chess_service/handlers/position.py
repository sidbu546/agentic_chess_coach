"""POST /v1/position: describe a position."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..rules import moves
from ..rules.status import game_status
from . import contract_v02 as wire
from .boards import board_from_ref

_INCLUDE_DEFAULTS = {"legal_moves": True, "facts": True, "pieces": False}


def describe(request: dict) -> dict:
    board = board_from_ref(request["position"])
    include = {**_INCLUDE_DEFAULTS, **request.get("include", {})}
    response = {
        "schema_version": SCHEMA_VERSION,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
        "legal_moves": ([wire.move(board, move) for move in moves.sorted_legal_moves(board)]
                        if include["legal_moves"] else []),
        "material": wire.material_summary(board),
        "facts": wire.facts(board) if include["facts"] else [],
    }
    if include["pieces"]:
        response["pieces"] = wire.pieces(board)
    return response

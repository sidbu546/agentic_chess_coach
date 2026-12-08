"""POST /v1/move: check one move and return the position after it."""
from __future__ import annotations

from .. import SCHEMA_VERSION
from ..rules import moves
from ..rules.status import game_status
from . import contract_v02 as wire
from .boards import board_from_ref


def _rejected(code: str, message: str, facts: list[dict] | None = None) -> dict:
    """An illegal move is a normal 200 response with `legal: false`."""
    reason: dict = {"code": code, "message": message}
    if facts:
        reason["facts"] = facts
    return {"schema_version": SCHEMA_VERSION, "legal": False, "move": None, "next": None,
            "position": None, "status": None, "reason": reason}


def play(request: dict) -> dict:
    board = board_from_ref(request["position"])
    text, notation = request["move"], request.get("notation", "uci")
    check = moves.check_move(board, text, notation)

    if check.problem == moves.GAME_OVER:
        return _rejected(moves.GAME_OVER, "The game is already over.")
    if check.problem == moves.UNPARSEABLE_MOVE:
        if notation == "san":
            return _rejected(moves.UNPARSEABLE_MOVE, f"{text!r} is not a legal move here.")
        return _rejected(moves.UNPARSEABLE_MOVE, f"{text!r} is not valid UCI.")
    if check.problem == moves.ILLEGAL_MOVE:
        if check.move is None:  # SAN that could not be matched to a move
            return _rejected(moves.ILLEGAL_MOVE, f"{text!r} is not a legal move here.")
        # Facts that explain the illegality: an absolute pin on the moving piece, and
        # any check the side to move is in. A null move has no moving piece.
        why = [wire.fact(pin) for pin in moves.absolute_pins_on(board, check.move.from_square)] if check.move else []
        why += wire.check_facts(board)
        return _rejected(moves.ILLEGAL_MOVE, f"{text} is not legal in this position.", why)

    played = wire.move(board, check.move)
    board.push(check.move)
    return {"schema_version": SCHEMA_VERSION, "legal": True, "move": played, "next": wire.position_ref(board),
            "position": wire.position(board), "status": wire.status(game_status(board)), "reason": None}

"""POST /v1/compare: compare candidate moves. No engine exists yet."""
from __future__ import annotations

from ..errors import ContractError, engine_unavailable
from ..rules.board import is_legal, parse_uci
from .boards import board_from_ref


def compare(request: dict) -> dict:
    """Check everything the rules can check, then report that there is no engine.

    The game must not be over and every compared move must be legal; both are 422s
    that do not depend on the engine.
    """
    board = board_from_ref(request["position"])
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot compare moves: the game is over.")
    for uci in request["moves"]:
        if not is_legal(board, parse_uci(uci)):
            raise ContractError("invalid_request",
                                f"{uci} is not legal here; use /v1/move to check legality first.",
                                details={"move": uci})
    raise engine_unavailable()

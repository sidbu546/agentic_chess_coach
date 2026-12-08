"""Turning a contract PositionRef into a board, with the contract's errors."""
from __future__ import annotations

import chess

from ..errors import ContractError
from ..rules.board import IllegalHistoryMove, InvalidFen, build_board


def board_from_ref(ref: dict) -> chess.Board:
    """The board for `{start_fen?, moves}`. Raises the 422 the contract defines for a bad position."""
    try:
        return build_board(ref.get("start_fen"), ref.get("moves", []))
    except InvalidFen as exc:
        raise ContractError("invalid_fen", str(exc)) from exc
    except IllegalHistoryMove as exc:
        raise ContractError("illegal_move_in_history", str(exc),
                            details={"index": exc.index, "move": exc.move}) from exc

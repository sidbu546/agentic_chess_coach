"""Game status: how the game stands, and which draws may be claimed."""
from __future__ import annotations

from dataclasses import dataclass

import chess

ONGOING = "ongoing"
THREEFOLD_REPETITION = "threefold_repetition"
FIFTY_MOVES = "fifty_moves"

# Endings that happen automatically. Threefold repetition and the fifty-move rule
# only give the side to move the right to claim, so they are not here.
_AUTOMATIC_ENDINGS = {
    chess.Termination.CHECKMATE: "checkmate",
    chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "insufficient_material",
    chess.Termination.FIVEFOLD_REPETITION: "fivefold_repetition",
    chess.Termination.SEVENTYFIVE_MOVES: "seventyfive_moves",
}


@dataclass(frozen=True)
class GameStatus:
    state: str
    is_game_over: bool
    in_check: bool
    winner: chess.Color | None
    claimable_draws: tuple[str, ...]


def game_status(board: chess.Board) -> GameStatus:
    outcome = board.outcome(claim_draw=False)
    state = ONGOING if outcome is None else _AUTOMATIC_ENDINGS.get(outcome.termination, ONGOING)
    claimable: list[str] = []
    if outcome is None:
        if board.can_claim_threefold_repetition():
            claimable.append(THREEFOLD_REPETITION)
        if board.can_claim_fifty_moves():
            claimable.append(FIFTY_MOVES)
    return GameStatus(
        state=state,
        is_game_over=outcome is not None,
        in_check=board.is_check(),
        winner=outcome.winner if outcome is not None else None,
        claimable_draws=tuple(claimable),
    )

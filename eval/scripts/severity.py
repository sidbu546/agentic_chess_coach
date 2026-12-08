"""Score transforms used for calibration (not part of the v0.2 wire contract)."""
from __future__ import annotations

import math

import chess.engine

# Matches apps/web/src/lib/chess.ts winChance (0..100) / 100.
LICHESS_K = 0.00368208
MATE_CP = 10_000


def cp_white(score: chess.engine.PovScore) -> int:
    white = score.white()
    if white.is_mate():
        mate = white.mate()
        assert mate is not None
        return MATE_CP if mate > 0 else -MATE_CP
    value = white.score()
    assert value is not None
    return value


def expected_score_lichess_curve(cp: int) -> float:
    """White's expected score in [0, 1] via the Lichess logistic used by the web app."""
    return 1.0 / (1.0 + math.exp(-LICHESS_K * cp))


def expected_score_python_chess(cp: int, ply: int = 30) -> float:
    """White's expected score via python-chess Score.wdl(model='lichess')."""
    wdl = chess.engine.Cp(cp).wdl(model="lichess", ply=ply)
    return (wdl.wins + wdl.draws / 2.0) / 1000.0


def gap_expected(cp_a: int, cp_b: int) -> float:
    """Advantage of A over B in expected-score units (White POV scores)."""
    return expected_score_lichess_curve(cp_a) - expected_score_lichess_curve(cp_b)

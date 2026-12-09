"""Run independent development controls through the real Game Review pipeline."""

import json

import chess

from phase10a1_games import (
    AnalysisConfig,
    Settings,
    _build_pool,
    build_game_document,
    run_pipeline,
)

# FEN, move, expected Brilliant eligibility. No frozen evaluation positions.
CONTROLS = {
    "bishop_stalemate_resource": ("8/8/8/8/8/1q6/8/KB1k4 w - - 0 1", "Bc2+", True),
    "exchange_stalemate_resource": ("8/3R4/8/8/8/1qkn4/8/K7 w - - 0 1", "Rxd3+", True),
    "rook_stalemate_resource": ("8/3R4/8/8/8/1qk5/8/K7 w - - 0 1", "Rd3+", True),
    "unsound_rook_offer": ("8/8/8/8/8/1q6/2k5/K3R3 w - - 0 1", "Rc1+", False),
    "protected_queen_mate": ("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "Qg7#", False),
}


def main():
    pool = _build_pool(Settings.from_env())
    if pool is None:
        raise RuntimeError("Stockfish is required")
    try:
        for name, (fen, san, eligible) in CONTROLS.items():
            board = chess.Board(fen)
            doc = build_game_document(
                {"start_fen": fen, "moves": [board.parse_san(san).uci()]}
            )
            report = run_pipeline(doc, pool, AnalysisConfig()).review_report
            row = report["moves"][0]
            print(
                json.dumps(
                    {"name": name, "fen": fen, "san": san, "classification": row}
                ),
                flush=True,
            )
            assert (row["primary"] == "brilliant") == eligible, name
    finally:
        pool.stop()


if __name__ == "__main__":
    main()

"""Run ordinary cold/warm Game Review and retain development evidence for paired replay."""

import argparse
import json
import pickle
import time
from pathlib import Path
from unittest.mock import patch

from phase10a1_games import (
    GAMES,
    AnalysisConfig,
    Settings,
    _build_pool,
    build_game_document,
    run_pipeline,
)

EXTRA = {
    "legals_mate": "1.e4 e5 2.Nf3 d6 3.Bc4 Bg4 4.Nc3 g6 5.Nxe5 Bxd1 6.Bxf7+ Ke7 7.Nd5#",
    "exchange_french": "1.e4 e6 2.d4 d5 3.exd5 exd5 4.Nf3 Nf6 5.Bd3 Bd6 6.O-O O-O 7.Re1 Re8 8.Rxe8+ Qxe8",
}


def main(directory, shadow=False, baseline=False):
    directory.mkdir(exist_ok=True, parents=True)
    games = {k: g["pgn"].split("]\n")[-1] for k, g in GAMES.items()} | EXTRA
    if baseline:
        from phase10a1_games import previous_classifier

        previous = previous_classifier()
    if shadow:
        import chess.engine
        from chess_service.game_analysis import pipeline
        from phase10a2a_compare import verify_rows

        verifier = chess.engine.SimpleEngine.popen_uci(
            Settings.from_env().stockfish_path
        )
        verifier.configure({"Hash": 64, "Threads": 1})
        evidence_only = pipeline.classify_game
    for config_name, cfg in (
        (
            "light",
            AnalysisConfig(stage1_depth=8, stage2_depth=10, stage2_max_positions=4),
        ),
        ("default", AnalysisConfig()),
    ):
        for name, moves in games.items():
            doc = build_game_document({"pgn": moves})
            pool = _build_pool(Settings.from_env())
            if pool is None:
                raise RuntimeError("Stockfish is required")
            try:
                physical_search = pool._worker.search
                work = []

                def measure(request):
                    result = physical_search(request)
                    work.append((result.nodes or 0, result.time_ms or 0))
                    return result

                with patch.object(
                    pool._worker, "search", side_effect=measure
                ) as physical:
                    for mode in ("cold", "warm"):
                        before = physical.call_count
                        hits = pool.cache.hits
                        start = time.perf_counter()
                        experiments = []
                        if shadow:

                            def classify_and_probe(plies, *, boards):
                                rows = evidence_only(plies, boards=boards)
                                experiments.extend(
                                    verify_rows(verifier, rows, plies, boards)
                                )
                                return rows

                            with patch.object(
                                pipeline, "classify_game", classify_and_probe
                            ):
                                result = run_pipeline(doc, pool, cfg)
                        elif baseline:
                            with patch(
                                "chess_service.game_analysis.pipeline.classify_game",
                                previous.classify_game,
                            ):
                                result = run_pipeline(doc, pool, cfg)
                        else:
                            result = run_pipeline(doc, pool, cfg)
                        print(
                            json.dumps(
                                dict(
                                    config=config_name,
                                    game=name,
                                    mode=mode,
                                    s=round(time.perf_counter() - start, 4),
                                    uci=physical.call_count - before,
                                    cache_hits=pool.cache.hits - hits,
                                    fresh_nodes=sum(n for n, _ in work[before:]),
                                    fresh_engine_ms=sum(ms for _, ms in work[before:]),
                                    shadow=experiments,
                                )
                            ),
                            flush=True,
                        )
                        if mode == "cold":
                            (directory / f"{config_name}-{name}.pkl").write_bytes(
                                pickle.dumps((doc, result))
                            )
            finally:
                pool.stop()
    if shadow:
        verifier.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--shadow", action="store_true")
    mode.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    main(args.directory, args.shadow, args.baseline)

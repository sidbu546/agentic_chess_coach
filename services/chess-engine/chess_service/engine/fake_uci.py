#!/usr/bin/env python3
"""A tiny UCI engine for lifecycle tests.

Speaks enough UCI for python-chess. Behaviour switches on the `go` line:

- `nodes 13` -> hang forever
- `nodes 17` -> exit the process
- `nodes 19` -> sleep 2s then answer
- otherwise  -> fixed MultiPV reply (e2e4 / d2d4 / g1f3)
"""
from __future__ import annotations

import sys
import time


def main() -> None:
    multipv = 1
    print("id name FakeStockfish 0.1", flush=True)
    print("id author Think64 tests", flush=True)
    print("option name Threads type spin default 1 min 1 max 1", flush=True)
    print("option name Hash type spin default 16 min 1 max 1024", flush=True)
    print("option name MultiPV type spin default 1 min 1 max 5", flush=True)
    print("uciok", flush=True)

    while True:
        line = sys.stdin.readline()
        if not line:
            return
        command = line.strip()
        if not command:
            continue
        if command == "isready":
            print("readyok", flush=True)
        elif command == "ucinewgame":
            pass
        elif command.startswith("position "):
            pass
        elif command.startswith("setoption "):
            if "name MultiPV" in command and "value" in command:
                multipv = int(command.split("value", 1)[1].strip())
        elif command.startswith("go"):
            if "nodes 13" in command:
                while True:
                    time.sleep(60)
            if "nodes 17" in command:
                sys.exit(2)
            if "nodes 19" in command:
                time.sleep(2.0)
            moves = ["e2e4", "d2d4", "g1f3"]
            for rank in range(1, multipv + 1):
                move = moves[min(rank - 1, len(moves) - 1)]
                score = 50 - 10 * (rank - 1)
                print(
                    f"info depth 5 seldepth 5 multipv {rank} score cp {score} "
                    f"nodes {1000 * rank} time 5 pv {move}",
                    flush=True,
                )
            print(f"bestmove {moves[0]}", flush=True)
        elif command == "stop":
            print("bestmove e2e4", flush=True)
        elif command == "quit":
            return


if __name__ == "__main__":
    main()

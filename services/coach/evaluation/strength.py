"""Playing strength: Think64 plays full games against Stockfish set to fixed Elo levels.

Every move, the coach is asked what it plays in the current position (with the full game history),
exactly as a player would ask in the web app, and must end with `FINAL: <move>`. The opponent is
Stockfish with UCI_LimitStrength at the given UCI_Elo (Stockfish's own rating scale, calibrated
against CCRL 40/4; not a FIDE or Lichess rating). Colours alternate. Games longer than --max-plies
are adjudicated by full-strength Stockfish (|eval| >= 3 pawns wins, otherwise a draw).

The estimated rating is the maximum-likelihood performance rating over all games (Elo formula).

Usage (chess service with Stockfish running):
    python -m evaluation.strength --chess-url http://127.0.0.1:8064 --stockfish /path/to/stockfish \
        --elos 1800,2200,2600 --games 2
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import random
import time
from pathlib import Path
from typing import Any

import chess
import chess.engine
import chess.pgn

from coach.agent import CoachAgent
from coach.app import make_llm
from coach.chess_client import ChessClient
from coach.config import Settings, TierConfig
from coach.memory import PlayerMemory
from coach.schemas import CoachRequest, PositionRef

from .puzzles.grade import final_line, tokens

HERE = Path(__file__).parent
QUESTION = ("We are playing a game and it is your move as {side}. Which move do you play? "
            "Give a one-sentence reason, then end with a last line exactly like: FINAL: <your move in SAN>")


def pick_move(board: chess.Board, text: str, lines: list[list[str]]) -> tuple[chess.Move | None, str]:
    line = final_line(text)
    for tok in tokens(line)[:1] if line else []:
        try:
            return board.parse_san(tok), "final"
        except ValueError:
            pass
    for l in lines:  # its first verified line, if it gave one
        if l:
            try:
                return board.parse_san(l[0]), "verified line"
            except ValueError:
                pass
    return None, "none"


async def play_game(agent: CoachAgent, memory: PlayerMemory, opp: chess.engine.UciProtocol, judge: chess.engine.UciProtocol,
                    elo: int, think64_white: bool, max_plies: int, game_no: int) -> dict[str, Any]:
    await opp.configure({"UCI_LimitStrength": True, "UCI_Elo": elo})
    board, moves, cost, fallbacks, forfeited = chess.Board(), [], 0.0, 0, False
    side = "white" if think64_white else "black"
    pid = f"p_strength-{elo}-{game_no}"
    memory.forget(pid)
    memory.update(pid, {"level": "advanced", "explanation_depth": "short"})
    while not board.is_game_over(claim_draw=True) and len(moves) < max_plies:
        if board.turn == (chess.WHITE if think64_white else chess.BLACK):
            req = CoachRequest(question=QUESTION.format(side=side), position=PositionRef(moves=[m.uci() for m in board.move_stack]),
                               last_move=None, player_id=pid, player_color=side, depth="auto")
            # An API failure (no credits, bad key, outage) raises LLMError and stops the run: it must
            # never turn into random moves.
            r = await agent.ask(req)
            cost += r.usage.cost_usd
            move, how = pick_move(board, r.answer, [[s.san for s in l.steps] for l in r.lines])
            if move is None:  # no legal move given: counted, then a random legal move keeps the game going
                fallbacks += 1
                move = random.choice(list(board.legal_moves))
            elif how != "final":
                fallbacks += 1
        else:
            move = (await opp.play(board, chess.engine.Limit(time=0.1))).move
        moves.append(board.san(move))
        board.push(move)
    outcome = board.outcome(claim_draw=True)
    if outcome:
        score = 0.5 if outcome.winner is None else float(outcome.winner == (chess.WHITE if think64_white else chess.BLACK))
        how_ended = outcome.termination.name.lower()
    else:  # adjudicate long games
        info = await judge.analyse(board, chess.engine.Limit(depth=18))
        cp = info["score"].pov(chess.WHITE if think64_white else chess.BLACK).score(mate_score=10000)
        score = 1.0 if cp >= 300 else 0.0 if cp <= -300 else 0.5
        how_ended = f"adjudicated ({cp:+d} cp)"
    game = chess.pgn.Game.from_board(board)
    game.headers.update({"White": "Think64" if think64_white else f"Stockfish {elo}",
                         "Black": f"Stockfish {elo}" if think64_white else "Think64", "Event": "Think64 strength test"})
    print(f"  game {game_no}: Think64 ({side}) vs Stockfish {elo}: {score} ({how_ended}, {len(moves)} plies, "
          f"{fallbacks} fallbacks, ${cost:.2f})", flush=True)
    return {"elo": elo, "think64": side, "score": score, "ended": how_ended, "plies": len(moves),
            "fallbacks": fallbacks, "cost_usd": round(cost, 4), "pgn": str(game)}


def performance(games: list[dict[str, Any]]) -> tuple[int, str]:
    """Maximum-likelihood Elo from the scores against each opponent rating."""
    total = sum(g["score"] for g in games)
    if total == 0:
        return min(g["elo"] for g in games) - 400, "lost every game: below this"
    if total == len(games):
        return max(g["elo"] for g in games) + 400, "won every game: above this"

    def ll(R: int) -> float:
        s = 0.0
        for g in games:
            p = 1 / (1 + 10 ** ((g["elo"] - R) / 400))
            s += g["score"] * math.log(p) + (1 - g["score"]) * math.log(1 - p)
        return s

    return max(range(0, 4000, 5), key=ll), "estimate"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chess-url", required=True)
    ap.add_argument("--stockfish", required=True)
    ap.add_argument("--model", default="gpt-6.2-sol")
    ap.add_argument("--elos", default="1800,2200,2600")
    ap.add_argument("--games", type=int, default=2, help="games per Elo level (colours alternate)")
    ap.add_argument("--max-plies", type=int, default=160)
    ap.add_argument("--parallel", type=int, default=3)
    args = ap.parse_args()
    for name in ("httpx", "httpx2", "coach", "openai", "chess.engine"):
        logging.getLogger(name).setLevel(logging.WARNING)
    random.seed(64)
    settings = Settings(chess_api_url=args.chess_url, fast=TierConfig(args.model, "low"),
                        deep=TierConfig(args.model, "high"), db_path=":memory:")
    chess_client, memory = ChessClient(args.chess_url), PlayerMemory(":memory:")
    agent = CoachAgent(settings, chess_client, make_llm(settings), memory)
    _, judge = await chess.engine.popen_uci(args.stockfish)
    sem = asyncio.Semaphore(args.parallel)
    plan = [(int(e), i) for e in args.elos.split(",") for i in range(args.games)]

    async def one(n: int, elo: int, i: int) -> dict[str, Any]:
        async with sem:
            _, opp = await chess.engine.popen_uci(args.stockfish)
            await opp.configure({"Threads": 1})
            try:
                return await play_game(agent, memory, opp, judge, elo, i % 2 == 0, args.max_plies, n)
            finally:
                await opp.quit()

    games = await asyncio.gather(*(one(n, e, i) for n, (e, i) in enumerate(plan, 1)))
    await judge.quit()
    await chess_client.aclose()
    rating, kind = performance(games)
    lines = ["# Playing strength", "", f"Think64 ({args.model}) vs Stockfish 17.1 with UCI_LimitStrength, "
             f"{args.games} games per level, colours alternating.", "",
             "| Stockfish level (UCI_Elo) | Games | Think64 score | Wins / draws / losses |", "| ---: | ---: | ---: | --- |"]
    for e in sorted({g["elo"] for g in games}):
        gs = [g for g in games if g["elo"] == e]
        w, d = sum(g["score"] == 1 for g in gs), sum(g["score"] == 0.5 for g in gs)
        lines.append(f"| {e} | {len(gs)} | {sum(g['score'] for g in gs)}/{len(gs)} | {w} / {d} / {len(gs) - w - d} |")
    moves = sum(g["plies"] for g in games) // 2
    lines += ["", f"**Performance rating: {rating}** ({kind}; Stockfish UCI_Elo scale, CCRL 40/4).", "",
              f"Moves where Think64 gave no usable FINAL move: {sum(g['fallbacks'] for g in games)} of about {moves}. "
              f"Cost: ${sum(g['cost_usd'] for g in games):.2f} for {len(games)} games."]
    md = "\n".join(lines)
    print("\n" + md)
    out = HERE / "results" / f"strength-{time.strftime('%Y%m%d-%H%M%S')}"
    out.parent.mkdir(exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"model": args.model, "games": games}, indent=1))
    out.with_suffix(".md").write_text(md + "\n")
    print(f"\nSaved {out}.json and .md")


if __name__ == "__main__":
    asyncio.run(main())

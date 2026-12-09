"""Fit to player rating: does the coach adapt its answers to who is asking?

The same questions are asked by players rated 800, 1500 and 2200 (beginner / intermediate /
advanced in player memory); only the rating changes. Every answer is scored automatically:

- readability: Flesch-Kincaid school grade of the text (lower = simpler)
- jargon: terms a beginner shouldn't meet unexplained (evaluation/checks.py JARGON)
- moves in words: share of piece moves explained in words, e.g. "Nf3 (knight to f3)"
- moves mentioned / longest line: how concrete the calculation is
- refuted claims: chess facts the verifier rejected (should be 0 at every level)

Usage (chess service with Stockfish running):
    python -m evaluation.levels --chess-url http://127.0.0.1:8064 --model gpt-6.2-sol
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import statistics
import time
from pathlib import Path
from typing import Any

import yaml

from coach.agent import CoachAgent
from coach.app import make_llm
from coach.chess_client import ChessClient
from coach.config import Settings, TierConfig
from coach.memory import PlayerMemory
from coach.schemas import CoachRequest, PositionRef

from .checks import GLOSSED_MOVE, JARGON, PIECE_MOVE

HERE = Path(__file__).parent
RATINGS = (800, 1500, 2200)
CASE_IDS = [
    "start-best-move-beginner", "nimzo-pin", "relative-pin-bg4", "mate-in-one", "italian-why",
    "last-move-blunder", "game-review-black", "material-count", "structure-doubled-pawns", "best-two-moves",
]
SAN = re.compile(r"(?<![\w])(?:O-O(?:-O)?|[KQRBN][a-h1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8](?:=[QRBN])?)[+#]?")


def syllables(word: str) -> int:
    word = word.lower().strip(".,;:!?()\"'")
    groups = re.findall(r"[aeiouy]+", word)
    n = len(groups) - (1 if word.endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def readability_grade(text: str) -> float:
    """Flesch-Kincaid grade level, ignoring move notation."""
    clean = SAN.sub(" ", text)
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", clean)
    sentences = max(1, len(re.findall(r"[.!?](\s|$)", clean)))
    if not words:
        return 0.0
    return round(0.39 * len(words) / sentences + 11.8 * sum(map(syllables, words)) / len(words) - 15.59, 1)


def measure(answer: str, lines: list[list[str]], verdicts: list[str]) -> dict[str, Any]:
    pieces = PIECE_MOVE.findall(answer)
    return {
        "words": len(answer.split()),
        "grade": readability_grade(answer),
        "jargon": sorted({m.group(0).lower() for m in JARGON.finditer(answer)}),
        "moves_in_words": round(len(GLOSSED_MOVE.findall(answer)) / len(pieces), 3) if pieces else None,
        "moves_mentioned": len(set(SAN.findall(answer))),
        "longest_line": max((len(l) for l in lines), default=0),
        "refuted": sum(v == "refuted" for v in verdicts),
    }


async def ask(agent: CoachAgent, memory: PlayerMemory, case: dict[str, Any], rating: int) -> dict[str, Any]:
    pid = f"p_levels-{case['id']}-{rating}"
    memory.forget(pid)
    memory.update(pid, {"rating": rating, "explanation_depth": "normal"})
    req = CoachRequest(question=case["question"], position=PositionRef(**case["position"]), player_id=pid,
                       last_move=case.get("last_move"), player_color=case.get("player_color"), depth="auto")
    try:
        r = await agent.ask(req)
    except Exception as exc:  # noqa: BLE001
        return {"id": case["id"], "rating": rating, "error": f"{type(exc).__name__}: {exc}", "cost_usd": 0.0}
    lines = [[s.san for s in l.steps] for l in r.lines]
    verdicts = [c.result.get("verdict") for c in r.claims]
    return {"id": case["id"], "rating": rating, "level": r.level, "question": case["question"], "answer": r.answer,
            "lines": lines, "claims": [{"text": c.checked or c.text, "verdict": v} for c, v in zip(r.claims, verdicts)],
            "cost_usd": r.usage.cost_usd, **measure(r.answer, lines, verdicts)}


def report(rows: list[dict[str, Any]]) -> str:
    ok = [r for r in rows if not r.get("error")]
    by = {k: [r for r in ok if r["rating"] == k] for k in RATINGS}
    avg = lambda xs: round(statistics.mean(xs), 2) if xs else None  # noqa: E731
    out = ["# Fit to player rating", "",
           f"{len(CASE_IDS)} questions × {len(RATINGS)} player ratings; only the rating changes. "
           f"Errors: {len(rows) - len(ok)}.", "",
           "| Player rating | Level | Words | Reading grade | Answers with jargon | Moves explained in words "
           "| Moves mentioned | Longest line | Refuted claims | $/answer |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for k, rs in by.items():
        glossed = [r["moves_in_words"] for r in rs if r["moves_in_words"] is not None]
        out.append(f"| {k} | {rs[0]['level'] if rs else '–'} | {avg([r['words'] for r in rs])} | {avg([r['grade'] for r in rs])} "
                   f"| {sum(bool(r['jargon']) for r in rs)}/{len(rs)} | {round(100 * avg(glossed)) if glossed else '–'}% "
                   f"| {avg([r['moves_mentioned'] for r in rs])} | {avg([r['longest_line'] for r in rs])} "
                   f"| {sum(r['refuted'] for r in rs)} | ${avg([r['cost_usd'] for r in rs]):.3f} |")
    lo, hi = RATINGS[0], RATINGS[-1]
    pairs = [(a, b) for a in by[lo] for b in by[hi] if a["id"] == b["id"]]
    checks = [
        (f"{lo} answers use no jargon terms or engine numbers", sum(not r["jargon"] for r in by[lo]), len(by[lo])),
        (f"{lo} answers explain at least 80% of piece moves in words",
         sum(r["moves_in_words"] is None or r["moves_in_words"] >= 0.8 for r in by[lo]), len(by[lo])),
        (f"{lo} answer is easier to read than the {hi} answer (same question)", sum(a["grade"] < b["grade"] for a, b in pairs), len(pairs)),
        (f"{hi} answer is at least as concrete as the {lo} answer (moves mentioned)",
         sum(b["moves_mentioned"] >= a["moves_mentioned"] for a, b in pairs), len(pairs)),
        ("no refuted chess claim at any level", sum(r["refuted"] == 0 for r in ok), len(ok)),
    ]
    out += ["", "## Does it adapt as it should?", "", "| Check | Passed |", "| --- | ---: |"]
    out += [f"| {name} | {k}/{n} |" for name, k, n in checks]
    out += ["", "Reading grade = Flesch-Kincaid school grade of the text, move notation ignored. Jargon = terms such as "
            "tempo, zugzwang, outpost or engine numbers like +0.35."]
    return "\n".join(out)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chess-url", required=True)
    ap.add_argument("--model", default="gpt-6.2-sol")
    ap.add_argument("--parallel", type=int, default=4)
    args = ap.parse_args()
    for name in ("httpx", "httpx2", "coach", "openai"):
        logging.getLogger(name).setLevel(logging.WARNING)
    cases = {c["id"]: c for c in yaml.safe_load((HERE / "cases.yaml").read_text())}
    settings = Settings(chess_api_url=args.chess_url, fast=TierConfig(args.model, "low"),
                        deep=TierConfig(args.model, "high"), db_path=":memory:")
    chess_client, memory = ChessClient(args.chess_url), PlayerMemory(":memory:")
    agent = CoachAgent(settings, chess_client, make_llm(settings), memory)
    sem = asyncio.Semaphore(args.parallel)

    async def one(cid: str, rating: int) -> dict[str, Any]:
        async with sem:
            r = await ask(agent, memory, cases[cid], rating)
            print(f"  {cid:26s} {rating}  {'ERROR' if r.get('error') else 'ok'}", flush=True)
            return r

    rows = await asyncio.gather(*(one(c, k) for c in CASE_IDS for k in RATINGS))
    await chess_client.aclose()
    md = report(rows)
    print("\n" + md)
    out = HERE / "results" / f"levels-{time.strftime('%Y%m%d-%H%M%S')}"
    out.parent.mkdir(exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps({"model": args.model, "rows": rows}, indent=1, ensure_ascii=False))
    out.with_suffix(".md").write_text(md + "\n")
    print(f"\nSaved {out}.json and .md; total ${sum(r['cost_usd'] for r in rows):.2f}")


if __name__ == "__main__":
    asyncio.run(main())

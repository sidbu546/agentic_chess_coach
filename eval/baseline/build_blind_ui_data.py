#!/usr/bin/env python3
"""Bake TEST blind-eval UI data: FEN, answers, scores, Stockfish MultiPV lines."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "eval"
CASES = EVAL / "dataset" / "cases.jsonl"
PACKET = EVAL / "baseline" / "system_c" / "blind_eval" / "test_blind_packet.json"
SCORES = EVAL / "baseline" / "system_c" / "blind_eval" / "test_blind_scores_jeet.json"
OUT = EVAL / "baseline" / "system_c" / "blind_eval" / "test_blind_ui_data.json"
CHESS_URL = "http://127.0.0.1:8064"


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        CHESS_URL + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def fen_of(position: dict) -> str:
    board = chess.Board(position.get("start_fen", chess.STARTING_FEN))
    for u in position.get("moves") or []:
        board.push_uci(u)
    return board.fen()


def fmt_score(s: dict) -> str:
    if not s:
        return "?"
    if s.get("type") == "mate":
        return f"M{s['value']}"
    return f"{s.get('value', 0) / 100:+.2f}"


def analyze_lines(position: dict) -> list[dict]:
    try:
        data = post("/v1/analyze", {"position": position, "limits": {"depth": 16, "multipv": 3}})
    except Exception as exc:  # noqa: BLE001
        return [{"error": str(exc)}]
    out = []
    for c in (data.get("analysis") or {}).get("candidates") or []:
        pv = c.get("pv") or []
        out.append(
            {
                "rank": c.get("rank"),
                "move": (c.get("move") or {}).get("san"),
                "score": fmt_score(c.get("score")),
                "line": " ".join(m.get("san", "") for m in pv[:10]),
            }
        )
    return out


def main() -> None:
    cases = {json.loads(line)["id"]: json.loads(line) for line in CASES.read_text().splitlines()}
    packet = json.loads(PACKET.read_text())
    scores_by_id = {}
    if SCORES.exists():
        try:
            scores_by_id = {it["id"]: it for it in json.loads(SCORES.read_text())["items"]}
        except json.JSONDecodeError:
            print("warning: scores file invalid; starting fresh scores")

    items = []
    for i, it in enumerate(packet["items"], start=1):
        case = cases[it["id"]]
        pos = case["position"]
        fen = fen_of(pos)
        scored = scores_by_id.get(it["id"], it)
        print(f"  [{i}/{len(packet['items'])}] {it['id']} analyze…", flush=True)
        items.append(
            {
                "index": i,
                "id": it["id"],
                "stratum": it["stratum"],
                "level": it["level"],
                "question": it["question"],
                "answer_A": it["answer_A"],
                "answer_B": it["answer_B"],
                "fen": fen,
                "side_to_move": fen.split()[1],
                "position": pos,
                "engine_lines": analyze_lines(pos),
                "preference": scored.get("preference"),
                "scores_A": scored.get("scores_A") or {"q1": None, "q2": None, "q3": None, "q4": None},
                "scores_B": scored.get("scores_B") or {"q1": None, "q2": None, "q3": None, "q4": None},
                "notes": scored.get("notes") or "",
            }
        )

    payload = {
        "split": "test",
        "n": len(items),
        "rater": "jeet",
        "rubric": [
            "1. Chess mechanism/explanation correct? (1-5)",
            "2. False or unsupported chess statement? (yes/no)",
            "3. Answers the user's question? (1-5)",
            "4. Appropriate for stated player level? (1-5)",
        ],
        "items": items,
    }
    OUT.write_text(json.dumps(payload, indent=2) + "\n")
    print("wrote", OUT)


if __name__ == "__main__":
    main()

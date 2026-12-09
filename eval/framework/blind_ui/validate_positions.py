#!/usr/bin/env python3
"""Validate evaluation case positions with python-chess (pilot + FINAL_TEST)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "eval"


def resulting_board(position: dict) -> chess.Board:
    board = chess.Board(position.get("start_fen", chess.STARTING_FEN))
    for u in position.get("moves") or []:
        move = chess.Move.from_uci(u)
        if move not in board.legal_moves:
            raise ValueError(f"illegal move {u} in {board.fen()}")
        board.push(move)
    return board


def validate_case(case: dict) -> list[str]:
    problems: list[str] = []
    cid = case.get("id", "?")
    pos = case.get("position") or {}
    try:
        board = resulting_board(pos)
    except Exception as e:  # noqa: BLE001
        return [f"{cid}: position invalid: {e}"]

    # Both kings should exist unless intentional exotic (none expected)
    if not board.king(chess.WHITE):
        problems.append(f"{cid}: missing white king")
    if not board.king(chess.BLACK):
        problems.append(f"{cid}: missing black king")

    # Packet fen alignment if present
    if case.get("fen"):
        if " ".join(case["fen"].split()[:4]) != " ".join(board.fen().split()[:4]):
            problems.append(f"{cid}: packet fen mismatch vs position")

    gt = case.get("ground_truth") or {}
    for key in ("expected_uci", "best_uci", "played_uci", "move_a_uci", "move_b_uci"):
        u = gt.get(key)
        if not u:
            continue
        try:
            mv = chess.Move.from_uci(u)
        except Exception:
            problems.append(f"{cid}: bad uci in ground_truth.{key}={u}")
            continue
        # Legality in the resulting position (for S1/S2/S3 style)
        if key in {"expected_uci", "best_uci", "played_uci", "move_a_uci", "move_b_uci"}:
            if mv not in board.legal_moves:
                # Some S4 checks are not "moves to play now"
                if case.get("stratum") in {"S1", "S2", "S3"}:
                    problems.append(f"{cid}: ground_truth.{key}={u} illegal in position")

    # Reference PV snippets if present
    ref = case.get("reference_evidence") or {}
    for line_key in ("solution_line_uci",):
        line = (gt.get(line_key) or ref.get(line_key) or [])
        b = board.copy()
        for i, u in enumerate(line):
            try:
                mv = chess.Move.from_uci(u)
            except Exception:
                problems.append(f"{cid}: bad ref line uci {u}")
                break
            if mv not in b.legal_moves:
                problems.append(f"{cid}: ref line illegal at ply {i}: {u}")
                break
            b.push(mv)

    if not (case.get("question") or "").strip():
        problems.append(f"{cid}: empty question")
    return problems


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def validate_pilot_packet(path: Path) -> list[str]:
    problems = []
    packet = json.loads(path.read_text())
    for it in packet.get("items") or []:
        if not it.get("answer_A") or not it.get("answer_B"):
            problems.append(f"{it.get('id')}: missing frozen answer")
        if not it.get("fen") and not it.get("position"):
            problems.append(f"{it.get('id')}: missing fen/position")
        if it.get("fen"):
            try:
                board = chess.Board(it["fen"])
                if board.king(chess.WHITE) is None or board.king(chess.BLACK) is None:
                    # allow incomplete only if fen says so
                    pass
            except Exception as e:  # noqa: BLE001
                problems.append(f"{it.get('id')}: bad packet fen: {e}")
            else:
                # 8 ranks
                if len(it["fen"].split()[0].split("/")) != 8:
                    problems.append(f"{it.get('id')}: fen does not have 8 ranks")
        # answers associated with same id/question
        if not it.get("question"):
            problems.append(f"{it.get('id')}: missing question")
    return problems


def main() -> None:
    all_problems: list[str] = []
    hist = EVAL / "dataset" / "cases.jsonl"
    ft = EVAL / "dataset" / "final_test_v1" / "cases.jsonl"
    pilot = EVAL / "framework" / "pilot" / "results" / "pilot_packet.json"

    for label, path in (("historical", hist), ("final_test", ft)):
        if not path.exists():
            continue
        cases = load_jsonl(path)
        for c in cases:
            all_problems.extend(validate_case(c))
        print(f"{label}: checked {len(cases)} cases")

    if pilot.exists():
        pp = validate_pilot_packet(pilot)
        all_problems.extend(pp)
        print(f"pilot_packet: checked {len(json.loads(pilot.read_text()).get('items') or [])} items")

    out = EVAL / "framework" / "blind_ui" / "validation_report.json"
    report = {"ok": not all_problems, "n_problems": len(all_problems), "problems": all_problems[:200]}
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"ok": report["ok"], "n_problems": report["n_problems"]}, indent=2))
    if all_problems:
        for p in all_problems[:30]:
            print(" ", p)
        sys.exit(1)


if __name__ == "__main__":
    main()

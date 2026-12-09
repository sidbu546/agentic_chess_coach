"""Dataset split integrity and basic leakage checks."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping


def load_cases_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def load_split(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def _membership(split: Mapping[str, Any]) -> tuple[set[str], set[str]]:
    dev = set(split.get("dev") or split.get("DEV") or [])
    test = set(split.get("test") or split.get("TEST") or [])
    if not dev and not test and "splits" in split:
        nested = split["splits"]
        dev = set(nested.get("dev") or [])
        test = set(nested.get("test") or [])
    return dev, test


def check_split_integrity(
    cases: Iterable[Mapping[str, Any]],
    split: Mapping[str, Any],
) -> dict[str, Any]:
    """Verify every case id appears exactly once across DEV/TEST membership."""
    case_ids = [c["id"] for c in cases]
    case_set = set(case_ids)
    problems: list[str] = []
    if len(case_ids) != len(case_set):
        problems.append("duplicate case ids in cases file")

    dev, test = _membership(split)
    if dev & test:
        problems.append(f"overlap DEV∩TEST n={len(dev & test)}")
    missing = case_set - (dev | test)
    if missing:
        problems.append(f"cases missing from split n={len(missing)}")
    extra = (dev | test) - case_set
    if extra:
        problems.append(f"split ids not in cases n={len(extra)}")

    return {
        "ok": not problems,
        "n_cases": len(case_set),
        "n_dev": len(dev),
        "n_test": len(test),
        "problems": problems,
    }


def fen_key(position: Mapping[str, Any]) -> str | None:
    """Best-effort resulting-position identity for leakage clustering."""
    moves = position.get("moves") or []
    start = position.get("start_fen")
    explicit = position.get("fen")
    try:
        import chess

        if start or moves:
            board = chess.Board(start or chess.STARTING_FEN)
            for u in moves:
                board.push_uci(str(u))
            parts = board.fen().split()
            return " ".join(parts[:4])
        if explicit:
            parts = str(explicit).split()
            return " ".join(parts[:4]) if len(parts) >= 4 else str(explicit)
        return None
    except Exception:
        # Fallback: start + move list
        fen = explicit or start
        if not fen:
            return None
        parts = str(fen).split()
        board_key = " ".join(parts[:4]) if len(parts) >= 4 else str(fen)
        if moves:
            return board_key + " | " + " ".join(str(m) for m in moves)
        return board_key


def check_fen_leakage(
    cases: Iterable[Mapping[str, Any]],
    split: Mapping[str, Any],
) -> dict[str, Any]:
    """Flag identical board keys appearing in both DEV and TEST."""
    by_id = {c["id"]: c for c in cases}
    dev, test = _membership(split)
    fen_to_ids: dict[str, list[str]] = defaultdict(list)
    for cid, case in by_id.items():
        pos = case.get("position") or {}
        key = fen_key(pos)
        if key:
            fen_to_ids[key].append(cid)

    leaks = []
    for key, ids in fen_to_ids.items():
        in_dev = [i for i in ids if i in dev]
        in_test = [i for i in ids if i in test]
        if in_dev and in_test:
            leaks.append({"fen_key": key, "dev": in_dev, "test": in_test})

    return {"ok": not leaks, "n_leaks": len(leaks), "leaks": leaks[:20]}

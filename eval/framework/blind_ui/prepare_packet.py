"""Prepare a protocol v1.0 blind packet from frozen system answers.

Sealed mapping is written separately from the rater-facing packet.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any


def _fen_of(position: dict) -> str:
    """Resulting FEN after start_fen + UCI moves. Requires python-chess."""
    try:
        import chess
    except ImportError as e:  # pragma: no cover
        raise SystemExit(
            "python-chess is required to build blind packets "
            "(use services/chess-engine/.venv/bin/python)"
        ) from e

    board = chess.Board(position.get("start_fen", chess.STARTING_FEN))
    for u in position.get("moves") or []:
        board.push_uci(u)
    return board.fen()


def build_packet(
    *,
    cases: list[dict[str, Any]],
    answers_x: dict[str, str],
    answers_y: dict[str, str],
    system_x: str,
    system_y: str,
    dataset_version: str,
    dataset_role: str,
    rater_seed: int,
    experiment_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    rng = random.Random(rater_seed)
    items_src = []
    for case in cases:
        cid = case["id"]
        if cid not in answers_x or cid not in answers_y:
            continue
        swap = rng.random() < 0.5
        a_text = answers_y[cid] if swap else answers_x[cid]
        b_text = answers_x[cid] if swap else answers_y[cid]
        pos = case.get("position") or {}
        fen = _fen_of(pos)
        items_src.append(
            {
                "id": cid,
                "stratum": case.get("stratum") or (case.get("meta") or {}).get("stratum"),
                "level": case.get("player_level")
                or case.get("level")
                or (case.get("meta") or {}).get("level"),
                "question": case.get("question") or (case.get("user") or {}).get("question"),
                "fen": fen,
                "side_to_move": (fen.split()[1] if fen else None),
                "position": pos,
                "reviewed_move": case.get("reviewed_move"),
                "answer_A": a_text,
                "answer_B": b_text,
                "swap": swap,
            }
        )
    rng.shuffle(items_src)
    items = []
    key_items = []
    for i, it in enumerate(items_src, start=1):
        items.append(
            {
                "index": i,
                "id": it["id"],
                "stratum": it["stratum"],
                "level": it["level"],
                "question": it["question"],
                "fen": it["fen"],
                "side_to_move": it["side_to_move"],
                "position": it["position"],
                "reviewed_move": it["reviewed_move"],
                "answer_A": it["answer_A"],
                "answer_B": it["answer_B"],
                # no system ids
            }
        )
        key_items.append(
            {
                "index": i,
                "id": it["id"],
                "swap": it["swap"],
                "A": system_y if it["swap"] else system_x,
                "B": system_x if it["swap"] else system_y,
            }
        )

    packet = {
        "protocol_version": "1.0",
        "rubric_version": "human_rubric_v1.0",
        "experiment_id": experiment_id,
        "dataset_version": dataset_version,
        "dataset_role": dataset_role,
        "rater_seed": rater_seed,
        "systems_blinded": True,
        "items": items,
    }
    sealed = {
        "protocol_version": "1.0",
        "experiment_id": experiment_id,
        "system_x": system_x,
        "system_y": system_y,
        "rater_seed": rater_seed,
        "items": key_items,
        "packet_sha256": hashlib.sha256(
            json.dumps(packet, sort_keys=True).encode()
        ).hexdigest(),
    }
    return packet, sealed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases", type=Path, required=True)
    ap.add_argument("--answers-x", type=Path, required=True, help="JSON {case_id: answer}")
    ap.add_argument("--answers-y", type=Path, required=True)
    ap.add_argument("--system-x", required=True)
    ap.add_argument("--system-y", required=True)
    ap.add_argument("--dataset-version", required=True)
    ap.add_argument("--dataset-role", default="DEVELOPMENT")
    ap.add_argument("--rater-seed", type=int, default=64)
    ap.add_argument("--experiment-id", required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    cases = [json.loads(l) for l in args.cases.read_text().splitlines() if l.strip()]
    ax = json.loads(args.answers_x.read_text())
    ay = json.loads(args.answers_y.read_text())
    packet, sealed = build_packet(
        cases=cases,
        answers_x=ax,
        answers_y=ay,
        system_x=args.system_x,
        system_y=args.system_y,
        dataset_version=args.dataset_version,
        dataset_role=args.dataset_role,
        rater_seed=args.rater_seed,
        experiment_id=args.experiment_id,
    )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "blind_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (args.out_dir / "sealed_key.json").write_text(json.dumps(sealed, indent=2) + "\n")
    print(f"wrote {len(packet['items'])} items → {args.out_dir}")


if __name__ == "__main__":
    main()

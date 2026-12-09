#!/usr/bin/env python3
"""Build a blind human-evaluation package pairing frozen B and C answers.

Removes system identifiers, randomizes A/B order per item (seed 64 by default).
Raters must not see the key until scoring is finished.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_B = ROOT / "eval" / "baseline" / "system_b" / "raw"
RAW_C = ROOT / "eval" / "baseline" / "system_c" / "raw"
OUT = ROOT / "eval" / "baseline" / "system_c" / "blind_eval"

RUBRIC = [
    "1. Is the chess mechanism/explanation correct? (1-5)",
    "2. Does the answer contain a false or unsupported chess statement? (yes/no)",
    "3. Does it answer the user's question? (1-5)",
    "4. Is it appropriate for the stated player level? (1-5)",
]


def load(split: str, root: Path) -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text()) for p in sorted((root / split).glob("*.json"))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    ap.add_argument("--seed", type=int, default=64)
    args = ap.parse_args()
    b = load(args.split, RAW_B)
    c = load(args.split, RAW_C)
    ids = sorted(set(b) & set(c))
    if not ids:
        raise SystemExit(f"no overlapping ids for split={args.split}")
    rng = random.Random(args.seed)
    items = []
    key = {}
    for cid in ids:
        # Randomize which system is A vs B.
        if rng.random() < 0.5:
            assign = {"A": "B", "B": "C"}
        else:
            assign = {"A": "C", "B": "B"}
        systems = {"B": b[cid], "C": c[cid]}
        item = {
            "id": cid,
            "stratum": b[cid].get("stratum"),
            "level": b[cid].get("level"),
            "question": b[cid].get("question"),
            "answer_A": systems[assign["A"]].get("answer"),
            "answer_B": systems[assign["B"]].get("answer"),
            "rubric": RUBRIC,
            "preference": None,
            "scores_A": {"q1": None, "q2": None, "q3": None, "q4": None},
            "scores_B": {"q1": None, "q2": None, "q3": None, "q4": None},
            "notes": "",
        }
        items.append(item)
        key[cid] = assign

    OUT.mkdir(parents=True, exist_ok=True)
    packet = {
        "split": args.split,
        "seed": args.seed,
        "n": len(items),
        "instructions": (
            "Rate independently. Do not try to guess which system is which. "
            "Fill scores for q1/q3/q4 (1-5); q2 is yes/no for false/unsupported statement. "
            "preference: A, B, or tie."
        ),
        "items": items,
    }
    (OUT / f"{args.split}_blind_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (OUT / f"{args.split}_blind_key.json").write_text(json.dumps({"seed": args.seed, "key": key}, indent=2) + "\n")
    lines = [f"# Blind evaluation — {args.split} (n={len(items)})\n\n## Rubric\n"]
    lines += [f"- {r}\n" for r in RUBRIC]
    for i, it in enumerate(items, 1):
        lines.append(f"\n## Item {i}: `{it['id']}` ({it['stratum']}, {it['level']})\n")
        lines.append(f"**Question:** {it['question']}\n")
        lines.append(f"\n### Answer A\n\n{it['answer_A']}\n")
        lines.append(f"\n### Answer B\n\n{it['answer_B']}\n")
        lines.append("\nScores A: q1__ q2__ q3__ q4__ | Scores B: q1__ q2__ q3__ q4__ | Pref: ___\n")
    (OUT / f"{args.split}_blind_booklet.md").write_text("".join(lines))
    digest = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]
    print(json.dumps({"n": len(items), "out": str(OUT), "key_sha16": digest}, indent=2))


if __name__ == "__main__":
    main()

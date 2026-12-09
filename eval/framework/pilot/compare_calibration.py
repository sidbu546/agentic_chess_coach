#!/usr/bin/env python3
"""Optional: compare two DEV calibration score exports.

Not required for protocol v1.0 sole-rater approval gates. Multi-rater
infrastructure remains available if a second export is ever produced.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from eval.framework.stats.agreement import (  # noqa: E402
    cohens_kappa,
    percent_agreement,
    weighted_cohens_kappa,
)

METRICS = ("CC", "EG", "CIC", "QR", "PV", "PLA")


def load_items(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text())
    return {it["id"]: it for it in data["items"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("rater_a", type=Path)
    ap.add_argument("rater_b", type=Path)
    args = ap.parse_args()
    a = load_items(args.rater_a)
    b = load_items(args.rater_b)
    common = sorted(set(a) & set(b))
    print(f"common_cases={len(common)}")

    prefs_a = [a[i].get("preference") for i in common]
    prefs_b = [b[i].get("preference") for i in common]
    print("preference_agreement", percent_agreement(prefs_a, prefs_b))
    print("preference_kappa", cohens_kappa(prefs_a, prefs_b))

    strong = []
    for m in METRICS:
        xa, xb = [], []
        for cid in common:
            for slot in ("A", "B"):
                va = ((a[cid].get("scores") or {}).get(slot) or {}).get(m)
                vb = ((b[cid].get("scores") or {}).get(slot) or {}).get(m)
                if isinstance(va, int) and isinstance(vb, int):
                    xa.append(va)
                    xb.append(vb)
                    if abs(va - vb) >= 2:
                        strong.append({"case": cid, "slot": slot, "metric": m, "a": va, "b": vb})
        print(m, "n", len(xa), "weighted_kappa", weighted_cohens_kappa(xa, xb))
    print("strong_disagreements_|delta|>=2", len(strong))
    for row in strong:
        print(" ", row)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build blinded C vs D human packet (sealed key separate)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
EVAL = ROOT / "eval"
UI = EVAL / "framework" / "blind_ui"
sys.path.insert(0, str(UI.parent))
from blind_ui.prepare_packet import build_packet  # noqa: E402

OUT = Path(__file__).resolve().parent
BLIND = OUT / "blind_eval"
RATER_SEED = 20261205


def main():
    cases = [json.loads(l) for l in (OUT / "cases.jsonl").read_text().splitlines() if l.strip()]
    answers_c, answers_d = {}, {}
    missing = []
    for c in cases:
        cid = c["id"]
        for system, store in (("C", answers_c), ("D", answers_d)):
            p = OUT / "raw" / system / f"{cid}.json"
            if not p.exists():
                missing.append(f"{system}:{cid}")
                continue
            row = json.loads(p.read_text())
            if row.get("error") or not row.get("answer"):
                missing.append(f"{system}:{cid}:{(row.get('error') or 'empty')[:80]}")
                continue
            store[cid] = row["answer"]
    if missing:
        raise SystemExit(f"Cannot build blind packet; missing/failed answers: {missing}")

    # Only cases with both answers
    cases_ok = [c for c in cases if c["id"] in answers_c and c["id"] in answers_d]
    packet, sealed = build_packet(
        cases=cases_ok,
        answers_x=answers_c,
        answers_y=answers_d,
        system_x="C",
        system_y="D",
        dataset_version="phase6_cumulative_cd_v1",
        dataset_role="CUMULATIVE_EVAL_HOLD",
        rater_seed=RATER_SEED,
        experiment_id="phase6_cumulative_cd_v1",
    )
    BLIND.mkdir(parents=True, exist_ok=True)
    (BLIND / "blind_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (BLIND / "sealed_key.json").write_text(json.dumps(sealed, indent=2) + "\n")
    # Copy UI assets
    for name in ("rater.html", "app.mjs"):
        shutil.copy2(UI / name, BLIND / name)
    if (UI / "vendor").exists():
        if (BLIND / "vendor").exists():
            shutil.rmtree(BLIND / "vendor")
        shutil.copytree(UI / "vendor", BLIND / "vendor")
    # Launch instructions
    (BLIND / "README_LAUNCH.md").write_text(
        f"""# Blind human evaluation — Phase 6 cumulative C vs D

**Systems are blinded.** Do not open `sealed_key.json` until ratings are locked.

## Prerequisites

1. Chess truth service on `http://127.0.0.1:8064` (Stockfish for live analysis in the UI).
2. Do **not** inspect `eval/framework/experiments/phase6_cumulative/raw/` during rating.

## Launch

```bash
cd {BLIND}
python3 -m http.server 8770
```

Open:

http://127.0.0.1:8770/rater.html?data=blind_packet.json&rater=jeet

## Rubric

Six metrics (CC, EG, CIC, QR, PV, PLA), critical_error, acceptable, preference, confidence,
qualitative comments, Ideal Reasoning — see `eval/framework/human/annotation_handbook.md`.

## After locking scores

Save scores JSON in this folder (e.g. `blind_scores_jeet.json`). Only then unblind with `sealed_key.json`.

n_items={len(cases_ok)} rater_seed={RATER_SEED}
"""
    )
    print(json.dumps({"n": len(cases_ok), "blind_dir": str(BLIND), "packet_items": len(packet["items"])}, indent=2))


if __name__ == "__main__":
    main()

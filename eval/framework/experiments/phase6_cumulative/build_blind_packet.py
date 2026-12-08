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

    # Clarify qualitative prompts for Phase 6E-oriented feedback (packet-local copy only).
    rater = (BLIND / "rater.html").read_text()
    rater = rater.replace(
        "<h2 style=\"margin-top:1rem\">Qualitative (optional)</h2>",
        "<h2 style=\"margin-top:1rem\">Qualitative (important for Phase 6E)</h2>",
    )
    rater = rater.replace(
        "<label>A · incorrect / unsupported / missing / correction</label>",
        "<label>A · wrong / unsupported / missed relationships / insufficient investigation / better reasoning / correction</label>",
    )
    rater = rater.replace(
        "<label>B · incorrect / unsupported / missing / correction</label>",
        "<label>B · wrong / unsupported / missed relationships / insufficient investigation / better reasoning / correction</label>",
    )
    rater = rater.replace(
        '<label style="display:block;margin:0.7rem 0 0.3rem;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;color:var(--muted)">Ideal reasoning</label>',
        '<label style="display:block;margin:0.7rem 0 0.3rem;font-size:0.7rem;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;color:var(--muted)">Ideal reasoning / ideal coaching answer</label>',
    )
    (BLIND / "rater.html").write_text(rater)

    (BLIND / "README_LAUNCH.md").write_text(
        f"""# Blind human evaluation — Phase 6 cumulative C vs D

**Systems are blinded.** Do **not** open `sealed_key.json` until ratings are locked.
Do **not** inspect `raw/C` or `raw/D` during rating.

## Prerequisites

1. Chess truth service: `curl -s http://127.0.0.1:8064/v1/health`
2. Sole rater: Jeet
3. Rubric: `eval/framework/human/annotation_handbook.md` (CC, EG, CIC, QR, PV, PLA)

## Launch

```bash
cd {BLIND}
python3 -m http.server 8770
```

Open:

**http://127.0.0.1:8770/rater.html?data=blind_packet.json&rater=jeet**

## What to record

- Six metrics per answer + critical_error + acceptable
- Preference + confidence
- Qualitative notes (wrong / unsupported / missed chess ideas / insufficient investigation / better alternative reasoning)
- Ideal Reasoning / ideal coaching answer (verbatim preserved for Phase 6E analysis)

Autosave is local to the browser. Export/download scores when done (e.g. `blind_scores_jeet.json` in this folder).

## After locking

Only then open `sealed_key.json` to map A/B → C/D.

n_items={len(cases_ok)} rater_seed={RATER_SEED} experiment_id=phase6_cumulative_cd_v1
"""
    )
    print(json.dumps({"n": len(cases_ok), "blind_dir": str(BLIND), "packet_items": len(packet["items"])}, indent=2))


if __name__ == "__main__":
    main()

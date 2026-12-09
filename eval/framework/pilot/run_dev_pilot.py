#!/usr/bin/env python3
"""Stage 4 DEV pilot: frozen B/C answers → v1.0 blind packet + synthetic sanity ratings.

No new LLM inference. Does not unblind for publication. Usability + metric check only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "eval"
sys.path.insert(0, str(ROOT))

try:
    import chess  # noqa: F401
except ImportError as e:  # pragma: no cover
    raise SystemExit(
        "python-chess required. Run with:\n"
        "  services/chess-engine/.venv/bin/python eval/framework/pilot/run_dev_pilot.py"
    ) from e

from eval.framework.blind_ui.prepare_packet import build_packet  # noqa: E402
from eval.framework.dataset.integrity import (  # noqa: E402
    check_fen_leakage,
    check_split_integrity,
    load_cases_jsonl,
    load_split,
)
from eval.framework.figures.generate import (  # noqa: E402
    dataset_composition,
    preference_bars,
    six_dim_quality,
    write_figure_bundle,
)
from eval.framework.stats.aggregate import (  # noqa: E402
    aggregate_answer_quality,
    paired_score_differences,
    preference_summary,
)
from eval.framework.stats.resample import paired_mean_diff_ci  # noqa: E402

OUT = EVAL / "framework" / "pilot" / "results"
CASES = EVAL / "dataset" / "cases.jsonl"
SPLIT = EVAL / "dataset" / "split.json"
RAW_B = EVAL / "baseline" / "system_b" / "raw" / "dev"
RAW_C = EVAL / "baseline" / "system_c" / "raw" / "dev"

def load_answers(raw_dir: Path) -> dict[str, str]:
    out = {}
    if not raw_dir.exists():
        return out
    for p in raw_dir.glob("*.json"):
        data = json.loads(p.read_text())
        cid = data.get("id") or p.stem
        ans = data.get("answer")
        if isinstance(ans, str):
            out[cid] = ans
    return out


def pick_pilot_ids(answers_b: dict[str, str], answers_c: dict[str, str], split_dev: set[str]) -> list[str]:
    """Choose up to 6 DEV cases present in both frozen runs, stratified."""
    common = sorted(set(answers_b) & set(answers_c) & split_dev)
    by_s = {s: [i for i in common if i.startswith(s.lower()) or i.startswith(s)] for s in ("s1", "s2", "s3", "s4")}
    # also handle S4 named ids
    by_s["s4"] = [i for i in common if i.startswith("s4_")]
    by_s["s1"] = [i for i in common if i.startswith("s1_")]
    by_s["s2"] = [i for i in common if i.startswith("s2_")]
    by_s["s3"] = [i for i in common if i.startswith("s3_")]
    chosen = []
    for key in ("s1", "s2", "s3", "s4"):
        bucket = by_s[key]
        for cid in bucket[:2 if key == "s1" else 1]:
            if cid not in chosen:
                chosen.append(cid)
        if len(chosen) >= 6:
            break
    while len(chosen) < min(6, len(common)):
        for cid in common:
            if cid not in chosen:
                chosen.append(cid)
            if len(chosen) >= 6:
                break
    return chosen


def synthetic_ratings(packet: dict, sealed: dict) -> list[dict]:
    """Deterministic placeholder ratings for pipeline verification only.

    NOT human judgments — labeled as pilot_synthetic.
    """
    key_by_id = {it["id"]: it for it in sealed["items"]}
    records = []
    for it in packet["items"]:
        mapping = key_by_id[it["id"]]
        # Mild synthetic preference toward C when present in slot
        prefer_c_slot = "A" if mapping["A"] == "C" else "B"
        scores = {
            "A": {
                "CC": 4, "EG": 3, "CIC": 3, "QR": 4, "PV": 3, "PLA": 3,
                "critical_error": False, "acceptable": True,
            },
            "B": {
                "CC": 4, "EG": 4, "CIC": 4, "QR": 4, "PV": 4, "PLA": 3,
                "critical_error": False, "acceptable": True,
            },
        }
        # bump the C slot slightly on EG
        c_slot = "A" if mapping["A"] == "C" else "B"
        scores[c_slot]["EG"] = 5
        records.append(
            {
                "case_id": it["id"],
                "rater_id": "pilot_synthetic",
                "rubric_version": "human_rubric_v1.0",
                "scores": scores,
                "preference": f"{prefer_c_slot}_preferred",
                "dataset_role": "DEVELOPMENT",
                "learning_eligible": True,
                "note": "SYNTHETIC — pipeline check only",
            }
        )
    return records


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cases = load_cases_jsonl(CASES)
    split = load_split(SPLIT)
    integrity = check_split_integrity(cases, split)
    leakage = check_fen_leakage(cases, split)
    (OUT / "integrity.json").write_text(json.dumps({"integrity": integrity, "fen_leakage": leakage}, indent=2) + "\n")

    answers_b = load_answers(RAW_B)
    answers_c = load_answers(RAW_C)
    # fallback: if system_b raw missing, try official paths
    if not answers_b:
        alt = EVAL / "baseline" / "system_b" / "official" / "raw" / "dev"
        answers_b = load_answers(alt)
    if not answers_c:
        alt = EVAL / "baseline" / "system_c" / "official" / "raw" / "dev"
        answers_c = load_answers(alt)

    dev_ids = set(split.get("dev") or [])
    pilot_ids = pick_pilot_ids(answers_b, answers_c, dev_ids)
    case_by_id = {c["id"]: c for c in cases}
    pilot_cases = [case_by_id[i] for i in pilot_ids if i in case_by_id]

    packet, sealed = build_packet(
        cases=pilot_cases,
        answers_x={i: answers_b[i] for i in pilot_ids},
        answers_y={i: answers_c[i] for i in pilot_ids},
        system_x="B",
        system_y="C",
        dataset_version=split.get("version", "2026-11-23.1"),
        dataset_role="DEVELOPMENT",
        rater_seed=64,
        experiment_id="dev_pilot_v1",
    )
    (OUT / "blind_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (OUT / "sealed_key.json").write_text(json.dumps(sealed, indent=2) + "\n")

    # Sync rater UI + Chessground vendor assets next to packet for local serve
    import shutil

    ui_dir = EVAL / "framework" / "blind_ui"
    for name in ("rater.html", "app.mjs", "REFERENCE_ANALYSIS.md"):
        src = ui_dir / name
        if src.exists():
            shutil.copy2(src, OUT / name)
    vendor_src = ui_dir / "vendor"
    vendor_dst = OUT / "vendor"
    if vendor_dst.exists():
        shutil.rmtree(vendor_dst)
    shutil.copytree(vendor_src, vendor_dst)
    (OUT / "pilot_packet.json").write_text(json.dumps(packet, indent=2) + "\n")

    records = synthetic_ratings(packet, sealed)
    (OUT / "synthetic_ratings.json").write_text(json.dumps(records, indent=2) + "\n")

    # Map slots to systems for figure labels only in sealed offline report
    # For aggregation we use A/B slots as-is
    agg_a = aggregate_answer_quality(records, slot="A")
    agg_b = aggregate_answer_quality(records, slot="B")
    pref = preference_summary(records)
    paired_eg = paired_score_differences(records, metric="EG")
    ci = paired_mean_diff_ci(paired_eg["diffs"])

    report = {
        "pilot": "dev_pilot_v1",
        "protocol_version": "1.0",
        "n_cases": len(pilot_ids),
        "case_ids": pilot_ids,
        "integrity_ok": integrity["ok"],
        "fen_leakage_ok": leakage["ok"],
        "answers_available": {"B": len(answers_b), "C": len(answers_c)},
        "aggregate_slot_A": agg_a,
        "aggregate_slot_B": agg_b,
        "preference": pref,
        "paired_EG": paired_eg,
        "paired_EG_ci": ci,
        "warning": "Ratings are SYNTHETIC for pipeline verification. Not human judgments.",
    }
    (OUT / "pilot_report.json").write_text(json.dumps(report, indent=2) + "\n")

    figs = [
        dataset_composition(pilot_cases, dataset_version=split.get("version", "2026-11-23.1")),
        six_dim_quality(
            records,
            system_labels={"A": "slot_A", "B": "slot_B"},
            dataset_version=split.get("version", "2026-11-23.1"),
        ),
        preference_bars(
            records,
            system_labels={"A": "slot_A", "B": "slot_B"},
            dataset_version=split.get("version", "2026-11-23.1"),
        ),
    ]
    write_figure_bundle(OUT / "figures", figures=figs, also_png=True)

    print(json.dumps({"ok": True, "n": len(pilot_ids), "out": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build blinded B/C packet for prospectively selected human_eval_subset_24."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
EVAL = ROOT / "eval"
FT = EVAL / "dataset" / "final_test_v1"
OUT = EVAL / "framework" / "experiments" / "official_v1"
RAW = OUT / "raw"
BLIND = OUT / "blind_eval"
UI = EVAL / "framework" / "blind_ui"

sys.path.insert(0, str(UI.parent))
from blind_ui.prepare_packet import build_packet  # noqa: E402


def load_answers(system: str) -> dict[str, str]:
    out = {}
    for p in sorted((RAW / system.lower()).glob("*.json")):
        row = json.loads(p.read_text())
        if row.get("answer") and not row.get("error"):
            out[row["id"]] = row["answer"]
    return out


def main() -> None:
    index = json.loads((FT / "index.json").read_text())
    sel = json.loads((FT / "human_subset_selection.json").read_text())
    want = set(sel["human_eval_subset_24"])
    cases = [
        json.loads(l)
        for l in (FT / "cases.jsonl").read_text().splitlines()
        if l.strip() and json.loads(l)["id"] in want
    ]
    cases = sorted(cases, key=lambda c: (c["stratum"], c["id"]))
    ax = load_answers("B")
    ay = load_answers("C")
    missing_b = sorted(want - set(ax))
    missing_c = sorted(want - set(ay))
    missing = sorted(set(missing_b) | set(missing_c))
    usable = sorted(want - set(missing))
    if missing:
        print(f"WARNING: excluding {len(missing)} human_24 cases without B+C answers: {missing}")
    cases = [c for c in cases if c["id"] in set(usable)]
    if len(cases) < 20:
        raise SystemExit(f"too few usable human cases: {len(cases)}")

    packet, sealed = build_packet(
        cases=cases,
        answers_x={k: ax[k] for k in usable},
        answers_y={k: ay[k] for k in usable},
        system_x="B",
        system_y="C",
        dataset_version=index["version"],
        dataset_role="FINAL_TEST",
        rater_seed=20261126,
        experiment_id="official_v1_final_test_bc24",
    )
    packet["human_subset"] = "human_eval_subset_24"
    packet["human_subset_planned_n"] = 24
    packet["human_subset_packet_n"] = len(packet["items"])
    packet["excluded_from_packet"] = [
        {
            "id": cid,
            "reason": "B/C generation failed: illegal start_fen (OPPOSITE_CHECK); dataset authoring defect",
        }
        for cid in missing
    ]
    packet["detailed_annotation_subset"] = [
        i for i in sel["detailed_annotation_subset_8"] if i in set(usable)
    ]
    packet["learning_eligible"] = False
    packet["instructions"] = (
        "Sole-rater official baseline. Score CC, EG, CIC, QR, PV, PLA; "
        "critical_error + acceptable; preference + confidence; qualitative notes; "
        "Ideal Reasoning. Do not open sealed_key.json. Do not try to identify systems. "
        f"Packet has {len(packet['items'])} of 24 planned human_eval cases "
        f"(excluded: {', '.join(missing) or 'none'})."
    )

    BLIND.mkdir(parents=True, exist_ok=True)
    (BLIND / "blind_packet.json").write_text(json.dumps(packet, indent=2) + "\n")
    (BLIND / "sealed_key.json").write_text(json.dumps(sealed, indent=2) + "\n")
    # UI assets
    for name in ("rater.html", "app.mjs"):
        src = UI / name
        if src.exists():
            shutil.copy2(src, BLIND / name)
    vendor = UI / "vendor"
    if vendor.exists():
        dst = BLIND / "vendor"
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(vendor, dst)

    ui_data = {
        "experiment_id": packet["experiment_id"],
        "n": len(packet["items"]),
        "packet": "blind_packet.json",
        "chess_api": "http://127.0.0.1:8064",
        "note": "Serve this directory; open rater.html?data=blind_packet.json&rater=jeet",
    }
    (BLIND / "README.md").write_text(
        "\n".join(
            [
                "# Official v1 blind B/C evaluation (n=24)",
                "",
                "Systems are blinded. **Do not open `sealed_key.json` until scoring is locked.**",
                "",
                "## Launch",
                "",
                "```bash",
                "cd eval/framework/experiments/official_v1/blind_eval",
                "python3 -m http.server 8767",
                "```",
                "",
                "Open:",
                "",
                "```text",
                "http://127.0.0.1:8767/rater.html?data=blind_packet.json&rater=jeet",
                "```",
                "",
                "Requires chess service on `:8064` for live Stockfish.",
                "",
                f"Items: {len(packet['items'])}. Detailed claim subset: 8 nested ids in packet metadata.",
                "FINAL_TEST feedback is learning_eligible=false.",
                "",
            ]
        )
    )
    (BLIND / "ui_meta.json").write_text(json.dumps(ui_data, indent=2) + "\n")
    print(f"wrote {len(packet['items'])} items → {BLIND}")


if __name__ == "__main__":
    main()

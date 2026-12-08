#!/usr/bin/env python3
"""Validate blind packet integrity against frozen dataset and sealed key."""
from __future__ import annotations

import json
from pathlib import Path

import chess

OUT = Path(__file__).resolve().parent
BLIND = OUT / "blind_eval"


def fen_after(pos: dict) -> str:
    b = chess.Board(pos.get("start_fen", chess.STARTING_FEN))
    for u in pos.get("moves") or []:
        b.push_uci(u)
    return b.fen()


def main():
    cases = {c["id"]: c for c in (json.loads(l) for l in (OUT / "cases.jsonl").read_text().splitlines() if l.strip())}
    packet = json.loads((BLIND / "blind_packet.json").read_text())
    sealed = json.loads((BLIND / "sealed_key.json").read_text())
    issues = []

    if len(packet["items"]) != 24:
        issues.append(f"expected 24 items, got {len(packet['items'])}")
    if len(sealed["items"]) != len(packet["items"]):
        issues.append("sealed/packet length mismatch")
    if packet.get("systems_blinded") is not True:
        issues.append("systems_blinded not true")
    if "system" in json.dumps(packet["items"]).lower() and '"system"' in json.dumps(packet):
        # soft: packet items should not expose C/D
        for it in packet["items"]:
            if "system" in it or "answer_C" in it or "answer_D" in it:
                issues.append(f"item {it.get('id')} exposes system identity field")

    packet_ids = [it["id"] for it in packet["items"]]
    if set(packet_ids) != set(cases):
        issues.append(f"id set mismatch: missing={set(cases)-set(packet_ids)} extra={set(packet_ids)-set(cases)}")
    if len(packet_ids) != len(set(packet_ids)):
        issues.append("duplicate packet ids")

    sealed_by_index = {it["index"]: it for it in sealed["items"]}
    for it in packet["items"]:
        cid = it["id"]
        case = cases[cid]
        # question/position match
        if it["question"] != case["question"]:
            issues.append(f"{cid}: question mismatch")
        if it["position"] != case["position"]:
            issues.append(f"{cid}: position mismatch")
        if it.get("level") != case.get("level"):
            issues.append(f"{cid}: level mismatch")
        expected_fen = fen_after(case["position"])
        if it["fen"] != expected_fen:
            issues.append(f"{cid}: fen mismatch")
        if not it.get("answer_A") or not it.get("answer_B"):
            issues.append(f"{cid}: missing answer text")
        # answers match sealed assignment to raw files
        key = sealed_by_index[it["index"]]
        raw_a = json.loads((OUT / "raw" / key["A"] / f"{cid}.json").read_text())
        raw_b = json.loads((OUT / "raw" / key["B"] / f"{cid}.json").read_text())
        if it["answer_A"] != raw_a.get("answer"):
            issues.append(f"{cid}: answer_A does not match sealed system {key['A']}")
        if it["answer_B"] != raw_b.get("answer"):
            issues.append(f"{cid}: answer_B does not match sealed system {key['B']}")
        # no preselected scores in packet
        for bad in ("scores", "preference", "critical_error", "CC", "EG"):
            if bad in it:
                issues.append(f"{cid}: unexpected rating field {bad} in packet")

    # sealed systems only C/D
    for it in sealed["items"]:
        if {it["A"], it["B"]} != {"C", "D"}:
            issues.append(f"sealed index {it['index']}: systems {it['A']}/{it['B']} not C/D")

    # UI assets present
    for name in ("rater.html", "app.mjs", "vendor"):
        if not (BLIND / name).exists():
            issues.append(f"missing UI asset {name}")

    report = {
        "schema": "phase6_cumulative_blind_validation_v0",
        "ok": not issues,
        "n_items": len(packet["items"]),
        "rater_seed": packet.get("rater_seed"),
        "experiment_id": packet.get("experiment_id"),
        "dataset_version": packet.get("dataset_version"),
        "issues": issues,
        "swap_rate": round(sum(1 for it in sealed["items"] if it["swap"]) / max(1, len(sealed["items"])), 3),
    }
    (BLIND / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if issues:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

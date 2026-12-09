"""Reusable experiment runner — compares arbitrary registered systems.

Does not execute LLM calls by itself; records manifests and pairs frozen outputs
or delegates to existing baseline scripts when invoked with an adapter.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from .. import PROTOCOL_VERSION


def prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def build_run_manifest(
    *,
    run_id: str,
    system_id: str,
    dataset_version: str,
    dataset_role: str,
    case_ids: Sequence[str],
    extras: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "schema_version": "run_manifest_v1.0",
        "run_id": run_id,
        "system_id": system_id,
        "protocol_version": PROTOCOL_VERSION,
        "dataset_version": dataset_version,
        "dataset_role": dataset_role,
        "case_ids": list(case_ids),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit_coach": None,
        "git_commit_chess_engine": None,
        "git_commit_eval": None,
        "prompt_hash": None,
        "tool_schema_hash": None,
        "model_alias": None,
        "model_resolved": None,
        "provider": None,
        "reasoning_settings": {},
        "sampling_settings": {},
        "engine_version": None,
        "search_budgets": {},
        "feature_flags": {},
        "notes": None,
    }
    if extras:
        manifest.update(dict(extras))
    return manifest


def pair_frozen_answers(
    *,
    case_ids: Sequence[str],
    answers_by_system: Mapping[str, Mapping[str, str]],
    system_x: str,
    system_y: str,
) -> list[dict[str, Any]]:
    """Build blind-ready pairs without revealing system ids in rater payload."""
    pairs = []
    for cid in case_ids:
        ax = (answers_by_system.get(system_x) or {}).get(cid)
        ay = (answers_by_system.get(system_y) or {}).get(cid)
        if ax is None or ay is None:
            continue
        pairs.append(
            {
                "case_id": cid,
                "answers": {"X": ax, "Y": ay},
                "systems_sealed": {"X": system_x, "Y": system_y},
            }
        )
    return pairs


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")

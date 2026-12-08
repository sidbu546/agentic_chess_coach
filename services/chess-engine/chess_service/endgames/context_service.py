"""HTTP-facing endgame context assembly (Phase 8B)."""
from __future__ import annotations

import json
import time
from typing import Any

from .. import SCHEMA_VERSION
from .conceptual_context import QUESTION_PROJECTIONS, build_endgame_context


def _prompt_text(compact: dict[str, Any]) -> str:
    """Short deterministic prompt block — not LLM-authored coaching."""
    lines = [
        f"Endgame context projection: {compact.get('projection')}",
    ]
    disp = compact.get("displayed_position") or {}
    if disp.get("fen"):
        lines.append(f"FEN: {disp['fen']}")
    sig = compact.get("signature") or {}
    if sig:
        lines.append(f"Material: {sig.get('relative_key') or sig.get('absolute_key')}")
    for key in ("techniques", "requested"):
        techs = compact.get(key) or []
        for t in techs[:3]:
            tech = t.get("technique") or t
            lines.append(f"- {tech.get('title')}: {tech.get('summary', '')[:160]}")
    if compact.get("uncertainty"):
        lines.append("Uncertainty: " + "; ".join(compact["uncertainty"][:3]))
    return "\n".join(lines)


def build_endgame_context_response(request: dict[str, Any]) -> dict[str, Any]:
    t0 = time.perf_counter()
    projection = request.get("projection") or "position_technique"
    if projection not in QUESTION_PROJECTIONS:
        projection = "position_technique"

    rich = build_endgame_context(
        position=request.get("position"),
        projection=projection,
        question_text=request.get("question") or "",
        requested_technique_ids=request.get("technique_ids") or None,
        requested_position_id=request.get("position_id"),
        include_tablebase=bool(request.get("include_tablebase", False)),
        include_candidates=bool(request.get("include_candidates", False))
        or projection == "candidate_comparison",
        include_trajectories=request.get("include_trajectories", True),
        compact=False,
        max_probes=int(request.get("max_probes") or 8),
    )
    from .conceptual_context import compact_projection

    prompt_ctx = compact_projection(rich, projection)
    elapsed = (time.perf_counter() - t0) * 1000
    return {
        "schema_version": SCHEMA_VERSION,
        "package": rich,
        "prompt_context": prompt_ctx,
        "prompt_text": _prompt_text(prompt_ctx),
        "meta": {
            "stockfish_searches": 0,
            "llm_calls": 0,
            "timing_ms": round(elapsed, 3),
            "projection": projection,
            "serialized_prompt_bytes": len(json.dumps(prompt_ctx, default=str)),
            "serialized_package_bytes": len(json.dumps(rich, default=str)),
        },
    }

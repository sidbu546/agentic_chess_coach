"""Prompt-facing progressive disclosure for opening context (Phase 7C).

Internal packages stay rich; this module emits a smaller slice for LLM input.
"""
from __future__ import annotations

import json
from typing import Any


def prompt_facing_context(
    package: dict[str, Any],
    *,
    path: str = "conceptual_synthesis",
    max_concepts: int = 4,
    max_trajectories: int = 2,
) -> dict[str, Any]:
    """Project a 7B conceptual package into a compact prompt payload."""
    projection = package.get("projection") or "general_opening_explanation"
    identity = package.get("identity") or {}
    concepts = package.get("concepts") or []
    structures = package.get("structure_matches") or []
    trajectories = ((package.get("trajectories") or {}).get("trajectories") or [])

    out: dict[str, Any] = {
        "schema": "opening_prompt_context_v7c",
        "path": path,
        "projection": projection,
        "identity": _identity_slice(identity, projection),
        "family_ids": (package.get("family_ids") or [])[:4],
        "uncertainty": (package.get("uncertainty") or [])[:4],
        "evidence_kinds": {
            "catalog_supported_identity": bool(identity.get("exact") or identity.get("last_historical")),
            "mechanical_dve": bool(package.get("dve_compact")),
            "source_supported_concepts": True,
            "llm_interpretation": "allowed_with_uncertainty",
            "engine_supported": False,
            "historical_statistics": False,
        },
        "notes": [
            "Distinguish current board facts from future typical plans.",
            "Concept cards are conditional guidance, not move prescriptions.",
            "Catalog descendants are illustrative, not frequency claims.",
            "SOURCE_SUPPORTED_DRAFT concepts are not expert-certified.",
        ],
    }

    if projection == "opening_identification" or path == "direct_lookup":
        # Identity-only progressive disclosure
        out["serialized_bytes"] = len(json.dumps(out, default=str))
        return out

    out["structures"] = [
        {
            "id": s.get("structure_id"),
            "kind": s.get("match_kind"),
            "title": s.get("title"),
            "facts": (s.get("facts") or [])[:2],
        }
        for s in structures[:4]
        if s.get("match_kind") in {"exact", "approximate", "related"}
    ]

    selected = []
    for c in concepts[:max_concepts]:
        concept = c.get("concept") or {}
        selected.append(
            {
                "id": concept.get("id"),
                "status": c.get("status"),
                "band": c.get("band") or concept.get("applicability_band"),
                "title": concept.get("title"),
                "summary": concept.get("summary"),
                "objectives": (concept.get("objectives") or [])[:2],
                "plans_white": (concept.get("plans_white") or [])[:2],
                "plans_black": (concept.get("plans_black") or [])[:2],
                "tradeoffs": (concept.get("tradeoffs") or [])[:2],
                "exceptions": (concept.get("exceptions") or [])[:1],
                "needs_live_investigation": concept.get("needs_live_investigation"),
                "validation_status": concept.get("validation_status"),
            }
        )
    out["concepts"] = selected

    # Suppressed: only ids + one reason (avoid dumping full cards)
    suppressed = package.get("suppressed_concepts") or []
    if suppressed and projection in {"structure_and_plan", "position_specific_investigation", "variation_comparison"}:
        out["suppressed"] = [
            {"id": (c.get("concept") or {}).get("id"), "reason": (c.get("reasons") or ["suppressed"])[0]}
            for c in suppressed[:3]
        ]

    if trajectories and projection not in {"opening_identification", "opening_recommendation"}:
        out["trajectories"] = [
            {
                "kind": t.get("kind"),
                "label": t.get("label"),
                "sans": (t.get("sans_from_start") or [])[:16],
                "provenance": t.get("provenance"),
                "structural_changes": (t.get("structural_changes") or [])[:4],
                "validated": t.get("validated"),
            }
            for t in trajectories[:max_trajectories]
        ]

    dve = package.get("dve_compact")
    if dve and projection in {"position_specific_investigation", "structure_and_plan", "variation_comparison"}:
        out["board_facts_lite"] = {
            "turn": dve.get("turn"),
            "kings": dve.get("kings"),
            "material_summary": dve.get("material_summary"),
            "legal_pawn_advances_sample": (dve.get("legal_pawn_advances_sample") or [])[:4],
        }

    if package.get("requested_opening"):
        out["requested_opening"] = package["requested_opening"]
    if package.get("board_opening"):
        out["board_opening"] = package["board_opening"]
    if package.get("contrast"):
        out["contrast"] = package["contrast"]

    out["serialized_bytes"] = len(json.dumps(out, default=str))
    return out


def _identity_slice(identity: dict[str, Any], projection: str) -> dict[str, Any]:
    exact = identity.get("exact") or []
    last = identity.get("last_historical")
    slice_: dict[str, Any] = {
        "status": identity.get("status"),
        "coverage": (identity.get("coverage") or {}).get("kind"),
        "exact": [
            {"name": e.get("name"), "eco": e.get("eco"), "entry_id": e.get("entry_id")}
            for e in exact[:3]
        ],
        "last_historical": (
            {"name": last.get("name"), "eco": last.get("eco"), "entry_id": last.get("entry_id")}
            if last
            else None
        ),
    }
    if projection == "opening_identification":
        slice_["caution"] = identity.get("caution")
    return slice_


def format_prompt_block(prompt_ctx: dict[str, Any]) -> str:
    """Human-readable block for coach context / Path A answers."""
    lines: list[str] = ["Opening evidence (deterministic catalog + concepts; not engine analysis):"]
    ident = prompt_ctx.get("identity") or {}
    exact = ident.get("exact") or []
    if exact:
        names = "; ".join(f"{e.get('name')} ({e.get('eco')})" for e in exact if e.get("name"))
        lines.append(f"- Identity: {names}")
    elif ident.get("last_historical"):
        lh = ident["last_historical"]
        lines.append(f"- Last historical catalog match: {lh.get('name')} ({lh.get('eco')})")
    else:
        lines.append(f"- Identity status: {ident.get('status') or 'unknown'}")
    if ident.get("coverage"):
        lines.append(f"- Catalog coverage: {ident['coverage']}")
    if prompt_ctx.get("requested_opening"):
        ro = prompt_ctx["requested_opening"]
        lines.append(f"- Requested opening reference: {ro.get('resolved_name') or ro.get('query')}")
        if ro.get("alternatives"):
            alts = ", ".join(a.get("name", "") for a in ro["alternatives"][:4])
            lines.append(f"- Other name matches: {alts}")
    if prompt_ctx.get("board_opening") and prompt_ctx.get("requested_opening"):
        bo = prompt_ctx["board_opening"]
        lines.append(
            f"- Current board opening (separate): "
            f"{(bo.get('exact') or [{}])[0].get('name') or bo.get('status')}"
        )
    fams = prompt_ctx.get("family_ids") or []
    if fams:
        lines.append(f"- Family associations: {', '.join(fams)}")
    for s in prompt_ctx.get("structures") or []:
        lines.append(f"- Structure ({s.get('kind')}): {s.get('title')} — {'; '.join(s.get('facts') or [])}")
    for c in prompt_ctx.get("concepts") or []:
        band = c.get("band") or ""
        lines.append(
            f"- Concept [{c.get('status')}/{band}] {c.get('title')}: {c.get('summary')}"
        )
        if c.get("tradeoffs"):
            lines.append(f"  Trade-offs: {'; '.join(c['tradeoffs'])}")
    for t in prompt_ctx.get("trajectories") or []:
        sans = " ".join(t.get("sans") or [])
        lines.append(f"- Illustrative line ({t.get('kind')}, {t.get('provenance')}): {sans}")
    for u in prompt_ctx.get("uncertainty") or []:
        lines.append(f"- Uncertainty: {u}")
    for n in (prompt_ctx.get("notes") or [])[:3]:
        lines.append(f"- Note: {n}")
    if prompt_ctx.get("contrast"):
        lines.append("- Contrastive evidence attached (mechanical peer delta + concepts).")
    return "\n".join(lines)

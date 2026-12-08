"""Inexpensive deterministic technique retrieval (Phase 8B).

Hard board predicates remain hard. Question tags never override failed predicates.
Requested-reference vs actual-board separation mirrors Phase 7C.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import chess

from ..recognition.patterns import MatchTier, PatternMatch, recognize_patterns
from ..recognition.signatures import material_signature
from .library_v1 import TECHNIQUES, get_technique
from .schema import EndgameTechnique

RetrievalKind = Literal[
    "general_explanation",
    "canonical_reference",
    "current_board_applicable",
    "future_transition",
    "related_investigation",
    "requested_by_name",
]


_TIER_RANK = {
    "exact_canonical": 4,
    "verified_pattern": 3,
    "related_geometry": 2,
    "suspected_applicability": 1,
    "no_match": 0,
}


@dataclass
class RetrievedTechnique:
    technique: EndgameTechnique
    kind: RetrievalKind
    match_tier: MatchTier | None = None
    reasons: list[str] = field(default_factory=list)
    failed_hard_predicates: list[str] = field(default_factory=list)

    def to_wire(self, *, compact: bool = True) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "match_tier": self.match_tier,
            "reasons": self.reasons,
            "failed_hard_predicates": self.failed_hard_predicates,
            "technique": self.technique.to_wire(compact=compact),
        }


@dataclass
class RetrievalResult:
    displayed_board: list[RetrievedTechnique]
    requested_reference: list[RetrievedTechnique]
    general: list[RetrievedTechnique]
    notes: list[str] = field(default_factory=list)

    def to_wire(self, *, compact: bool = True) -> dict[str, Any]:
        return {
            "displayed_board": [r.to_wire(compact=compact) for r in self.displayed_board],
            "requested_reference": [r.to_wire(compact=compact) for r in self.requested_reference],
            "general": [r.to_wire(compact=compact) for r in self.general],
            "notes": self.notes,
        }


def _pattern_by_id(patterns: list[PatternMatch]) -> dict[str, PatternMatch]:
    return {p.pattern_id: p for p in patterns}


def _material_ok(tech: EndgameTechnique, rel_key: str) -> bool:
    if not tech.material_constraints:
        return True
    return rel_key in tech.material_constraints


def _hard_board_match(
    tech: EndgameTechnique,
    patterns: dict[str, PatternMatch],
    rel_key: str,
) -> tuple[bool, MatchTier | None, list[str]]:
    """Return (ok, tier, failures)."""
    failures: list[str] = []
    if tech.material_constraints and not _material_ok(tech, rel_key):
        failures.append(f"material:{rel_key}")
    min_rank = _TIER_RANK.get(tech.required_pattern_min_tier, 3)
    best_tier: MatchTier | None = None
    if tech.required_pattern_ids:
        found = False
        for pid in tech.required_pattern_ids:
            pm = patterns.get(pid)
            if pm is None:
                failures.append(f"pattern_missing:{pid}")
                continue
            rank = _TIER_RANK.get(pm.tier, 0)
            if best_tier is None or rank > _TIER_RANK.get(best_tier, 0):
                best_tier = pm.tier
            if rank >= min_rank:
                found = True
            else:
                failures.append(f"pattern_tier:{pid}={pm.tier}")
        if not found and tech.required_pattern_ids:
            if f"pattern_missing:{tech.required_pattern_ids[0]}" not in failures:
                pass
    ok = len(failures) == 0 if (tech.material_constraints or tech.required_pattern_ids) else True
    # Recompute ok: material must pass; each required pattern must meet min tier
    if tech.material_constraints and not _material_ok(tech, rel_key):
        ok = False
    if tech.required_pattern_ids:
        ok = False
        for pid in tech.required_pattern_ids:
            pm = patterns.get(pid)
            if pm and _TIER_RANK.get(pm.tier, 0) >= min_rank:
                ok = True
                best_tier = pm.tier
                break
        if not ok:
            failures = failures or [f"required_patterns_unmet:{tech.required_pattern_ids}"]
    return ok, best_tier, failures


def _tag_match(tech: EndgameTechnique, question_text: str) -> bool:
    q = question_text.lower()
    if tech.id.replace("_", " ") in q or tech.id in q:
        return True
    if tech.title.lower() in q:
        return True
    return any(tag.lower() in q for tag in tech.question_tags)


def retrieve_techniques(
    board: chess.Board | None,
    *,
    question_text: str = "",
    requested_technique_ids: list[str] | None = None,
    projection: str = "position_technique",
) -> RetrievalResult:
    """Retrieve techniques for displayed board and/or named requests.

    Asking 'is this Lucena?' on a non-Lucena board → no unconditional Lucena current_board claim.
    Asking 'teach me Lucena' → general_explanation even if board unrelated.
    """
    notes: list[str] = [
        "Question tags never override failed hard board predicates for current_board claims.",
        "Named pattern claims are separate from tablebase outcomes.",
    ]
    patterns_list = recognize_patterns(board) if board is not None else []
    patterns = _pattern_by_id(patterns_list)
    rel_key = material_signature(board).relative_key if board is not None else ""

    displayed: list[RetrievedTechnique] = []
    requested: list[RetrievedTechnique] = []
    general: list[RetrievedTechnique] = []

    q = question_text or ""
    teach_mode = any(
        w in q.lower()
        for w in ("teach", "explain", "what is", "how does", "learn", "show me")
    ) or projection in ("general_technique", "named_theoretical")

    # Explicit id requests
    for tid in requested_technique_ids or []:
        tech = get_technique(tid)
        if tech is None:
            notes.append(f"unknown_technique_id:{tid}")
            continue
        if board is not None:
            ok, tier, fails = _hard_board_match(tech, patterns, rel_key)
            if ok:
                requested.append(
                    RetrievedTechnique(tech, "current_board_applicable", tier, reasons=["requested_id"], failed_hard_predicates=[])
                )
            else:
                requested.append(
                    RetrievedTechnique(
                        tech,
                        "requested_by_name",
                        tier,
                        reasons=["requested_id_not_established_on_board"],
                        failed_hard_predicates=fails,
                    )
                )
                if teach_mode or projection == "general_technique":
                    general.append(
                        RetrievedTechnique(tech, "general_explanation", reasons=["teach_or_general_projection"])
                    )
        else:
            general.append(RetrievedTechnique(tech, "general_explanation", reasons=["no_board"]))

    # Tag-based named requests (without forcing current_board)
    if q:
        for tech in TECHNIQUES:
            if not _tag_match(tech, q):
                continue
            if any(r.technique.id == tech.id for r in requested + general):
                continue
            if board is not None:
                ok, tier, fails = _hard_board_match(tech, patterns, rel_key)
                if ok and tech.applicability_band == "current_board":
                    requested.append(
                        RetrievedTechnique(
                            tech,
                            "current_board_applicable",
                            tier,
                            reasons=["question_tag_and_board_match"],
                        )
                    )
                else:
                    # User mentioned the name — give general or related, NOT unconditional classification
                    kind: RetrievalKind = "general_explanation" if teach_mode or not ok else "related_investigation"
                    if projection == "named_theoretical":
                        kind = "general_explanation"
                    requested.append(
                        RetrievedTechnique(
                            tech,
                            kind if not ok else "related_investigation",
                            tier,
                            reasons=["question_mentions_technique"],
                            failed_hard_predicates=fails if not ok else [],
                        )
                    )
            else:
                general.append(RetrievedTechnique(tech, "general_explanation", reasons=["question_tag"]))

    # Board-applicable scan (competing techniques allowed)
    if board is not None and projection not in ("general_technique",):
        for tech in TECHNIQUES:
            if tech.applicability_band not in ("current_board", "future_transition", "related_investigation"):
                # Still surface strong pattern matches
                pass
            ok, tier, fails = _hard_board_match(tech, patterns, rel_key)
            if ok and tech.required_pattern_ids:
                if any(r.technique.id == tech.id for r in displayed):
                    continue
                displayed.append(
                    RetrievedTechnique(
                        tech,
                        "current_board_applicable",
                        tier,
                        reasons=["hard_predicates_satisfied"],
                    )
                )
            elif tech.material_constraints and _material_ok(tech, rel_key) and tech.tier <= 2:
                # Material matches but pattern incomplete → related
                if any(r.technique.id == tech.id for r in displayed + requested):
                    continue
                pm_tiers = [
                    patterns[p].tier
                    for p in tech.required_pattern_ids
                    if p in patterns and patterns[p].tier != "no_match"
                ]
                if pm_tiers or not tech.required_pattern_ids:
                    displayed.append(
                        RetrievedTechnique(
                            tech,
                            "related_investigation",
                            max(pm_tiers, key=lambda t: _TIER_RANK[t]) if pm_tiers else None,
                            reasons=["material_match_incomplete_pattern"],
                            failed_hard_predicates=fails,
                        )
                    )

    # General conceptual when projection asks for it
    if projection == "general_technique" and not general:
        # Prefer tag match else first tier1 mates if empty
        for tech in TECHNIQUES:
            if _tag_match(tech, q) or (not q and tech.tier == 1 and tech.category == "elementary_mate"):
                general.append(RetrievedTechnique(tech, "general_explanation", reasons=["general_projection"]))
                if q:
                    break
        if not general and q:
            notes.append("No technique matched question tags for general explanation.")

    return RetrievalResult(displayed, requested, general, notes=notes)

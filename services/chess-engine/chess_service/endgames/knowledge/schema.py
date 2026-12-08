"""Conditional endgame technique knowledge schema (Phase 8B).

Lightweight — reuses Phase 6/7 applicability-band ideas without a heavy ontology.
Not every field is required for every general principle.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

EndgameCategory = Literal[
    "elementary_mate",
    "pawn_ending",
    "rook_ending",
    "minor_piece_ending",
    "queen_ending",
    "mixed",
    "general_principle",
]

ApplicabilityBand = Literal[
    "general_explanation",  # teach the idea regardless of displayed board
    "canonical_reference",  # curated reference position
    "current_board",  # hard predicates on present board
    "future_transition",  # may apply after a transition
    "related_investigation",  # related; needs more evidence
]

MilestoneStatus = Literal[
    "achieved",
    "pending",
    "blocked",
    "not_applicable",
    "unknown",
]

ProvenanceType = Literal[
    "mechanically_validated",
    "source_supported",
    "established_conceptual",
    "llm_assisted_draft",
    "independently_checked_example",
    "expert_reviewed",
]


@dataclass
class SubgoalSpec:
    id: str
    title: str
    description: str
    # Optional predicate id resolved in progress.py
    progress_predicate: str | None = None
    prerequisites: list[str] = field(default_factory=list)
    revisit_allowed: bool = True

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EndgameTechnique:
    id: str
    title: str
    summary: str
    category: EndgameCategory
    applicability_band: ApplicabilityBand
    conceptual_explanation: str
    overall_objective: str
    # Material: relative keys e.g. KQvK, KRPvKR — empty means no hard material gate
    material_constraints: list[str] = field(default_factory=list)
    # Pattern ids from recognition that support current_board applicability
    required_pattern_ids: list[str] = field(default_factory=list)
    required_pattern_min_tier: str = "verified_pattern"
    forbidden_pattern_notes: list[str] = field(default_factory=list)
    attacker_role: str = "material_advantage_side"
    defender_role: str = "defending_side"
    subgoals: list[SubgoalSpec] = field(default_factory=list)
    prerequisites: list[str] = field(default_factory=list)
    candidate_maneuver_classes: list[str] = field(default_factory=list)
    progress_indicators: list[str] = field(default_factory=list)
    defensive_resources: list[str] = field(default_factory=list)
    alternative_approaches: list[str] = field(default_factory=list)
    invalidating_conditions: list[str] = field(default_factory=list)
    common_mistakes: list[str] = field(default_factory=list)
    illustrative_position_ids: list[str] = field(default_factory=list)
    trajectory_ids: list[str] = field(default_factory=list)
    question_tags: list[str] = field(default_factory=list)
    needs_live_investigation: bool = False
    tier: int = 1  # 1–3 priority
    has_deterministic_progress: bool = False
    provenance: dict[str, Any] = field(default_factory=dict)
    validation_status: str = "ESTABLISHED_CONCEPTUAL"
    version: str = "1"

    def to_wire(self, *, compact: bool = False) -> dict[str, Any]:
        if not compact:
            d = asdict(self)
            return d
        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "category": self.category,
            "applicability_band": self.applicability_band,
            "overall_objective": self.overall_objective,
            "subgoal_ids": [s.id for s in self.subgoals],
            "defensive_resources": self.defensive_resources[:6],
            "common_mistakes": self.common_mistakes[:4],
            "needs_live_investigation": self.needs_live_investigation,
            "tier": self.tier,
            "has_deterministic_progress": self.has_deterministic_progress,
            "validation_status": self.validation_status,
            "provenance_type": (self.provenance or {}).get("type"),
        }

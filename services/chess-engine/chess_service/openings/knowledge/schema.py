"""Opening conceptual knowledge schema (Phase 7B).

Extends Phase 6C ideas without requiring the coach process: concepts live next to
the opening catalog so chess-engine can build conceptual context packages.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ConceptScope = Literal[
    "general",
    "opening_family",
    "structure",
    "conditional_plan",
    "variation",
]

ApplicabilityBand = Literal[
    "opening_description",  # how the opening is typically understood
    "future_typical",  # may apply later along representative paths
    "current_board",  # hard predicates on the present position
]


@dataclass
class OpeningConcept:
    id: str
    scope: ConceptScope
    title: str
    summary: str
    applicability_band: ApplicabilityBand
    family_ids: list[str] = field(default_factory=list)
    variation_name_substrings: list[str] = field(default_factory=list)
    structure_ids: list[str] = field(default_factory=list)
    # Hard board predicates: structure match ids required / forbidden
    required_structure_ids: list[str] = field(default_factory=list)
    forbidden_structure_ids: list[str] = field(default_factory=list)
    # Soft tags for question routing (never override failed hard predicates)
    question_tags: list[str] = field(default_factory=list)
    objectives: list[str] = field(default_factory=list)
    plans_white: list[str] = field(default_factory=list)
    plans_black: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    disconfirming: list[str] = field(default_factory=list)
    typical_piece_placements: list[str] = field(default_factory=list)
    candidate_breaks: list[str] = field(default_factory=list)
    tactical_notes: list[str] = field(default_factory=list)
    tradeoffs: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    needs_live_investigation: bool = False
    representative_refs: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)
    validation_status: str = "SOURCE_SUPPORTED_DRAFT"
    version: str = "1"

    def to_wire(self, *, compact: bool = False) -> dict[str, Any]:
        if not compact:
            return asdict(self)
        return {
            "id": self.id,
            "scope": self.scope,
            "title": self.title,
            "summary": self.summary,
            "applicability_band": self.applicability_band,
            "objectives": self.objectives[:4],
            "plans_white": self.plans_white[:3],
            "plans_black": self.plans_black[:3],
            "tradeoffs": self.tradeoffs[:3],
            "exceptions": self.exceptions[:3],
            "candidate_breaks": self.candidate_breaks[:4],
            "needs_live_investigation": self.needs_live_investigation,
            "validation_status": self.validation_status,
            "provenance_type": (self.provenance or {}).get("type"),
        }

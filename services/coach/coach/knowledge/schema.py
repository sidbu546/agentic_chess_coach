"""Versioned conditional knowledge records — inspectable JSON, not an encyclopedia."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

LIBRARY_PATH = Path(__file__).with_name("library_v1.json")
SCHEMA_VERSION = "knowledge_record_v1"


@dataclass
class KnowledgeRecord:
    id: str
    concept: str
    category: str
    description: str
    applicable_fact_kinds: list[str] = field(default_factory=list)
    question_tags: list[str] = field(default_factory=list)
    suggested_hypotheses: list[str] = field(default_factory=list)
    candidate_guidance: str = ""
    required_facts: list[str] = field(default_factory=list)
    suggested_procedures: list[str] = field(default_factory=list)
    opponent_resources: list[str] = field(default_factory=list)
    evidence_requirements: list[str] = field(default_factory=list)
    disconfirming_evidence: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)
    teaching_guidance: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)
    validation_status: str = "DRAFT"
    version: str = "1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> KnowledgeRecord:
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in raw.items() if k in known})

    def advisory_card(self) -> str:
        """Compact advisory text for the LLM — conditional, not a conclusion."""
        lines = [
            f"[{self.id}] {self.concept} ({self.category})",
            f"Idea: {self.description}",
        ]
        if self.suggested_hypotheses:
            lines.append("Possible hypotheses to investigate (not facts): " + "; ".join(self.suggested_hypotheses[:3]))
        if self.suggested_procedures:
            lines.append("Suggested checks: " + ", ".join(self.suggested_procedures[:4]))
        if self.evidence_requirements:
            lines.append("To support a claim you need: " + "; ".join(self.evidence_requirements[:3]))
        if self.disconfirming_evidence:
            lines.append("Disconfirm if: " + "; ".join(self.disconfirming_evidence[:2]))
        if self.exceptions:
            lines.append("Exceptions: " + "; ".join(self.exceptions[:2]))
        if self.teaching_guidance:
            lines.append("Teaching note: " + self.teaching_guidance)
        lines.append("Advisory only — retrieve ≠ applicable ≠ true.")
        return "\n".join(lines)


def load_library(path: Path | None = None) -> list[KnowledgeRecord]:
    p = path or LIBRARY_PATH
    data = json.loads(p.read_text())
    assert data.get("schema") == SCHEMA_VERSION
    return [KnowledgeRecord.from_dict(r) for r in data.get("records", [])]

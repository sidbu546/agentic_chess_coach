"""Per-request tablebase probe budgets."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProbeBudget:
    max_probes: int = 16
    used: int = 0
    notes: list[str] = field(default_factory=list)

    def allow(self) -> bool:
        if self.used >= self.max_probes:
            self.notes.append("probe budget exhausted")
            return False
        return True

    def record(self, n: int = 1, note: str = "") -> None:
        self.used += n
        if note:
            self.notes.append(note)

    def to_wire(self) -> dict:
        return {"max_probes": self.max_probes, "used": self.used, "notes": self.notes[-8:]}

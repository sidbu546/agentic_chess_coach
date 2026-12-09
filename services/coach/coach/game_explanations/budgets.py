"""Shared investigation budgets for a Game Explanations job (Phase 9C).

Budgets are shared across historical roots — not reset per moment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExplanationBudgets:
    max_moments: int = 6
    max_llm_calls: int = 4
    max_tool_calls: int = 36
    max_engine_searches: int = 18
    max_skill_invocations: int = 24
    max_verification_revisions: int = 1
    max_tool_rounds_per_llm: int = 8

    llm_calls: int = 0
    tool_calls: int = 0
    engine_searches: int = 0
    skill_invocations: dict[str, int] = field(default_factory=dict)
    verification_attempts: int = 0
    cancelled: bool = False
    notes: list[str] = field(default_factory=list)

    ENGINE_TOOLS = frozenset(
        {
            "analyze_position",
            "compare_moves",
            "review_move",
            "review_last_move",
            "analyze_threats",
            "analyze_tactics",
            "analyze_strategy",
            "analyze_endgame",
            "explore_line",
        }
    )

    def snapshot(self) -> dict[str, Any]:
        return {
            "limits": {
                "max_moments": self.max_moments,
                "max_llm_calls": self.max_llm_calls,
                "max_tool_calls": self.max_tool_calls,
                "max_engine_searches": self.max_engine_searches,
                "max_skill_invocations": self.max_skill_invocations,
                "max_verification_revisions": self.max_verification_revisions,
                "max_tool_rounds_per_llm": self.max_tool_rounds_per_llm,
            },
            "used": {
                "llm_calls": self.llm_calls,
                "tool_calls": self.tool_calls,
                "engine_searches": self.engine_searches,
                "skill_invocations": dict(self.skill_invocations),
                "verification_attempts": self.verification_attempts,
            },
            "cancelled": self.cancelled,
            "notes": self.notes[-8:],
        }

    def allow_llm(self) -> bool:
        if self.cancelled:
            return False
        if self.llm_calls >= self.max_llm_calls:
            self.notes.append("llm_budget_exhausted")
            return False
        return True

    def record_llm(self) -> None:
        self.llm_calls += 1

    def allow_tool(self, name: str) -> bool:
        if self.cancelled:
            return False
        if self.tool_calls >= self.max_tool_calls:
            self.notes.append("tool_budget_exhausted")
            return False
        total_skills = sum(self.skill_invocations.values())
        if total_skills >= self.max_skill_invocations and name in self.ENGINE_TOOLS | {
            "inspect_relationships",
            "consult_knowledge",
            "opening_context",
            "endgame_context",
            "tablebase_probe",
        }:
            self.notes.append("skill_budget_exhausted")
            return False
        if name in self.ENGINE_TOOLS and self.engine_searches >= self.max_engine_searches:
            self.notes.append("engine_search_budget_exhausted")
            return False
        return True

    def record_tool(self, name: str) -> None:
        self.tool_calls += 1
        self.skill_invocations[name] = self.skill_invocations.get(name, 0) + 1
        if name in self.ENGINE_TOOLS:
            self.engine_searches += 1

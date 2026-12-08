"""Coach service settings, read from the environment (see .env.example)."""
from __future__ import annotations

import os
from pathlib import Path
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class TierConfig:
    model: str
    effort: str


@dataclass(frozen=True)
class Settings:
    chess_api_url: str = field(default_factory=lambda: _env("CHESS_API_URL", "http://localhost:8064").rstrip("/"))
    llm: str = field(default_factory=lambda: _env("COACH_LLM", "auto"))
    fast: TierConfig = field(
        default_factory=lambda: TierConfig(_env("COACH_MODEL_FAST", "gpt-6.1-sol"), _env("COACH_EFFORT_FAST", "low"))
    )
    deep: TierConfig = field(
        default_factory=lambda: TierConfig(_env("COACH_MODEL_DEEP", "gpt-6.1-sol"), _env("COACH_EFFORT_DEEP", "high"))
    )
    # Player memory (SQLite). ":memory:" keeps it in RAM only.
    db_path: str = field(default_factory=lambda: _env("COACH_DB_PATH", str(Path(__file__).resolve().parents[1] / "data" / "players.sqlite3")))
    port: int = field(default_factory=lambda: int(_env("COACH_PORT", "8065")))
    cors_origins: tuple[str, ...] = field(
        default_factory=lambda: tuple(o.strip() for o in _env("COACH_CORS_ORIGINS", "http://localhost:5173").split(","))
    )
    # One revision round after /v1/verify, then the safe fallback.
    max_revisions: int = 1
    # Tool-call rounds per model run before the model must answer.
    max_tool_rounds: int = 6
    # Phase 6C conditional knowledge (advisory retrieval into context / consult_knowledge).
    knowledge_enabled: bool = field(
        default_factory=lambda: _env("COACH_KNOWLEDGE", "1") not in ("0", "false", "False", "no")
    )
    knowledge_limit: int = field(default_factory=lambda: int(_env("COACH_KNOWLEDGE_LIMIT", "4")))
    # Phase 6D.1 Threat Analysis skill exposure (tool + prompt guidance still mention it when on).
    threat_analysis_enabled: bool = field(
        default_factory=lambda: _env("COACH_THREAT_ANALYSIS", "1") not in ("0", "false", "False", "no")
    )
    # Phase 6D.2 Tactical Mechanism Analysis skill exposure.
    tactical_mechanism_enabled: bool = field(
        default_factory=lambda: _env("COACH_TACTICAL_MECHANISM", "1") not in ("0", "false", "False", "no")
    )
    # Phase 6D.3 Strategic Reasoning skill exposure.
    strategic_reasoning_enabled: bool = field(
        default_factory=lambda: _env("COACH_STRATEGIC_REASONING", "1") not in ("0", "false", "False", "no")
    )
    # Phase 7C opening intelligence (prefetch + optional tool).
    opening_context_enabled: bool = field(
        default_factory=lambda: _env("COACH_OPENING_CONTEXT", "1") not in ("0", "false", "False", "no")
    )
    opening_max_skill_calls: int = field(default_factory=lambda: int(_env("COACH_OPENING_MAX_SKILLS", "2")))
    opening_max_tool_rounds: int = field(default_factory=lambda: int(_env("COACH_OPENING_MAX_TOOL_ROUNDS", "4")))
    # Phase 8C endgame intelligence (prefetch + tools + optional TB-aware ReviewMove).
    endgame_context_enabled: bool = field(
        default_factory=lambda: _env("COACH_ENDGAME_CONTEXT", "1") not in ("0", "false", "False", "no")
    )
    endgame_max_skill_calls: int = field(default_factory=lambda: int(_env("COACH_ENDGAME_MAX_SKILLS", "2")))
    endgame_max_tool_rounds: int = field(default_factory=lambda: int(_env("COACH_ENDGAME_MAX_TOOL_ROUNDS", "4")))
    endgame_max_tb_probes: int = field(default_factory=lambda: int(_env("COACH_ENDGAME_MAX_TB_PROBES", "4")))
    endgame_tablebase_review: bool = field(
        default_factory=lambda: _env("COACH_ENDGAME_TB_REVIEW", "1") not in ("0", "false", "False", "no")
    )

    def resolved_llm(self) -> str:
        if self.llm == "auto":
            return "openai" if os.environ.get("OPENAI_API_KEY") else "scripted"
        return self.llm

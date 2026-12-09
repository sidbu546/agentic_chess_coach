"""Shared ply-indexed full-game analysis evidence (Phase 9A contract)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Completeness = Literal["complete", "partial", "incomplete", "failed"]
AssessmentKind = Literal[
    "multipv_rank",
    "root_restricted",
    "missing_incompatible",
    "terminal",
    "unavailable",
]


@dataclass
class CandidateEvidence:
    rank: int
    uci: str
    san: str
    score: dict[str, Any]
    depth: int
    pv_uci: list[str] = field(default_factory=list)
    pv_san: list[str] = field(default_factory=list)


@dataclass
class PlayedMoveAssessment:
    kind: AssessmentKind
    played_uci: str | None
    played_san: str | None
    best_uci: str | None = None
    best_san: str | None = None
    played_score: dict[str, Any] | None = None
    best_score: dict[str, Any] | None = None
    # Compatible parent-root comparison only; None when not established.
    cp_loss_estimate: int | None = None
    note: str | None = None


@dataclass
class PlyEvidence:
    ply: int
    node_id: str | None
    position_key: str
    position: dict[str, Any]
    fen: str
    side_to_move: str
    played_move_uci: str | None
    played_move_san: str | None
    is_actual_game_move: bool
    evaluation: dict[str, Any] | None  # top candidate score, white POV
    candidates: list[CandidateEvidence]
    played_assessment: PlayedMoveAssessment | None
    search: dict[str, Any]
    opening: dict[str, Any] | None = None
    endgame: dict[str, Any] | None = None
    critical_signals: list[dict[str, Any]] = field(default_factory=list)
    stage: str = "stage1"
    completeness: Completeness = "incomplete"
    provenance: dict[str, Any] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)

    def as_wire(self) -> dict[str, Any]:
        return {
            "ply": self.ply,
            "node_id": self.node_id,
            "position_key": self.position_key,
            "position": self.position,
            "fen": self.fen,
            "side_to_move": self.side_to_move,
            "played_move_uci": self.played_move_uci,
            "played_move_san": self.played_move_san,
            "is_actual_game_move": self.is_actual_game_move,
            "evaluation": self.evaluation,
            "candidates": [
                {
                    "rank": c.rank,
                    "uci": c.uci,
                    "san": c.san,
                    "score": c.score,
                    "depth": c.depth,
                    "pv_uci": c.pv_uci,
                    "pv_san": c.pv_san,
                }
                for c in self.candidates
            ],
            "played_assessment": None
            if self.played_assessment is None
            else {
                "kind": self.played_assessment.kind,
                "played_uci": self.played_assessment.played_uci,
                "played_san": self.played_assessment.played_san,
                "best_uci": self.played_assessment.best_uci,
                "best_san": self.played_assessment.best_san,
                "played_score": self.played_assessment.played_score,
                "best_score": self.played_assessment.best_score,
                "cp_loss_estimate": self.played_assessment.cp_loss_estimate,
                "note": self.played_assessment.note,
            },
            "search": self.search,
            "opening": self.opening,
            "endgame": self.endgame,
            "critical_signals": self.critical_signals,
            "stage": self.stage,
            "completeness": self.completeness,
            "provenance": self.provenance,
            "limitations": self.limitations,
        }


@dataclass
class GameAnalysisResult:
    schema_version: str
    game_id: str
    revision_id: str
    branch_id: str
    config_id: str
    config: dict[str, Any]
    engine: dict[str, Any] | None
    status: Completeness
    plies: dict[int, PlyEvidence]  # keyed by parent ply (position before played move)
    critical_moments: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    review_report: dict[str, Any] | None = None

    def ply(self, n: int) -> PlyEvidence | None:
        return self.plies.get(n)

    def as_wire(self) -> dict[str, Any]:
        ordered = [self.plies[k].as_wire() for k in sorted(self.plies)]
        return {
            "schema_version": self.schema_version,
            "game_id": self.game_id,
            "revision_id": self.revision_id,
            "branch_id": self.branch_id,
            "config_id": self.config_id,
            "config": self.config,
            "engine": self.engine,
            "status": self.status,
            "ply_count": len(ordered),
            "plies": ordered,
            "critical_moments": self.critical_moments,
            "diagnostics": self.diagnostics,
            "error": self.error,
            "review_report": self.review_report,
        }

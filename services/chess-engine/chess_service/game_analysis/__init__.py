"""Phase 9A/9B — shared full-game analysis and deterministic Game Review.

Provides validated game documents, batch job lifecycle, multi-stage scanning,
ply-indexed evidence, move classification, accuracy, and structured reports.
AI Game Explanations remain Phase 9C.
"""

from .config import AnalysisConfig, DEFAULT_ANALYSIS_CONFIG
from .document import ValidatedGameDocument, build_game_document, InvalidGameDocument
from .evidence import GameAnalysisResult, PlyEvidence
from .jobs import GameAnalysisJobStore, JobRecord, JobStatus
from .methodology import METHODOLOGY_VERSION
from .report import build_game_review_report

__all__ = [
    "AnalysisConfig",
    "DEFAULT_ANALYSIS_CONFIG",
    "ValidatedGameDocument",
    "build_game_document",
    "InvalidGameDocument",
    "GameAnalysisResult",
    "PlyEvidence",
    "GameAnalysisJobStore",
    "JobRecord",
    "JobStatus",
    "METHODOLOGY_VERSION",
    "build_game_review_report",
]

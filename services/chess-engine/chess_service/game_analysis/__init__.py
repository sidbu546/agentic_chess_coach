"""Phase 9A — shared full-game analysis infrastructure.

Provides validated game documents, batch job lifecycle, two-stage scanning,
ply-indexed evidence, and critical-moment candidate signals. Game Review UI
and AI Game Explanations are deferred to later phases.
"""

from .config import AnalysisConfig, DEFAULT_ANALYSIS_CONFIG
from .document import ValidatedGameDocument, build_game_document, InvalidGameDocument
from .evidence import GameAnalysisResult, PlyEvidence
from .jobs import GameAnalysisJobStore, JobRecord, JobStatus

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
]

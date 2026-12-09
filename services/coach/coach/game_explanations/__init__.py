"""Phase 9C — AI Game Explanations.

Composes existing coach skills + shared Game Review evidence into an
evidence-grounded game narrative. Does not redesign classification.
"""

from .artifact import ARTIFACT_SCHEMA_VERSION, ExplanationStatus
from .budgets import ExplanationBudgets
from .orchestrator import GameExplanationOrchestrator
from .selection import select_instructional_moments
from .store import ExplanationStore

__all__ = [
    "ARTIFACT_SCHEMA_VERSION",
    "ExplanationBudgets",
    "ExplanationStatus",
    "ExplanationStore",
    "GameExplanationOrchestrator",
    "select_instructional_moments",
]

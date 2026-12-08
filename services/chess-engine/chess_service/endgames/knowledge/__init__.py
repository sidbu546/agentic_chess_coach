"""Endgame technique knowledge (Phase 8B)."""
from __future__ import annotations

from .schema import EndgameTechnique, SubgoalSpec, MilestoneStatus
from .library_v1 import TECHNIQUES, get_technique, all_techniques
from .retrieve import retrieve_techniques, RetrievalResult
from .progress import assess_technique_progress, TechniqueProgress

__all__ = [
    "EndgameTechnique",
    "SubgoalSpec",
    "MilestoneStatus",
    "TECHNIQUES",
    "get_technique",
    "all_techniques",
    "retrieve_techniques",
    "RetrievalResult",
    "assess_technique_progress",
    "TechniqueProgress",
]

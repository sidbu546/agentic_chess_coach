"""Conditional chess knowledge (Phase 6C).

Knowledge is advisory: it suggests hypotheses and investigations, never chess truth.
"""
from .retrieve import KnowledgeHit, retrieve_knowledge
from .schema import KnowledgeRecord, load_library

__all__ = ["KnowledgeHit", "KnowledgeRecord", "load_library", "retrieve_knowledge"]

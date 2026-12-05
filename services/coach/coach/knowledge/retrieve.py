"""Deterministic, bounded knowledge retrieval — advisory only."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from .schema import KnowledgeRecord, load_library

DEFAULT_LIMIT = 4
MAX_LIMIT = 6


@dataclass
class KnowledgeHit:
    record: KnowledgeRecord
    score: float
    reasons: list[str]

    def card(self) -> str:
        why = ", ".join(self.reasons[:3])
        return f"{self.record.advisory_card()}\n(matched because: {why})"


@lru_cache(maxsize=1)
def _library() -> tuple[KnowledgeRecord, ...]:
    return tuple(load_library())


def reload_library() -> None:
    _library.cache_clear()


def _fact_kinds(facts: list[dict[str, Any]] | None) -> set[str]:
    return {f.get("kind") for f in (facts or []) if f.get("kind")}


def _question_tokens(question: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9']+", (question or "").lower()) if len(t) > 2}


def _tag_hits(record: KnowledgeRecord, question: str, question_tokens: set[str]) -> list[str]:
    hits = []
    q = (question or "").lower()
    for tag in record.question_tags:
        tl = tag.lower()
        if tl in q or tl in question_tokens:
            hits.append(tag)
    return hits


def score_record(
    record: KnowledgeRecord,
    *,
    fact_kinds: set[str],
    question: str,
    question_tokens: set[str],
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    tags = _tag_hits(record, question, question_tokens)
    is_method = (
        record.category in ("negative_control", "methodology")
        or record.validation_status == "METHODOLOGY"
    )

    # Methodology / negative-control cards activate only on explicit question cues —
    # never from fact overlap alone (prevents indiscriminate principle spam).
    if is_method:
        if not tags:
            return 0.0, ["methodology requires explicit question tags"]
        score += 2.0 * len(tags)
        reasons.append("methodology tags: " + ",".join(tags))
        return score, reasons

    # Fact applicability (required kinds if specified).
    required = []
    for req in record.required_facts:
        if "|" in req:
            required.append(set(req.split("|")))
        elif req:
            required.append({req})
    if required:
        if all(fact_kinds & alt for alt in required):
            score += 3.0
            reasons.append("required facts present")
        else:
            if not tags:
                return 0.0, ["missing required facts"]
            score += 0.5
            reasons.append("required facts missing but question tags matched")

    applicable = set(record.applicable_fact_kinds)
    overlap = fact_kinds & applicable
    if overlap:
        score += 2.0 * len(overlap)
        reasons.append("fact kinds: " + ",".join(sorted(overlap)))

    for tag in tags:
        score += 1.0
        reasons.append(f"question tag '{tag}'")

    # Prefer DEV-aligned / general principles slightly when tied.
    if record.validation_status in ("DEV_ALIGNED", "GENERAL", "VERIFICATION_ALIGNED"):
        score += 0.1

    return score, reasons


def retrieve_knowledge(
    *,
    facts: list[dict[str, Any]] | None,
    question: str,
    limit: int = DEFAULT_LIMIT,
    enabled: bool = True,
    library: list[KnowledgeRecord] | None = None,
) -> list[KnowledgeHit]:
    """Return a small ranked set of advisory principles. Empty if disabled."""
    if not enabled:
        return []
    limit = max(1, min(int(limit), MAX_LIMIT))
    records = library if library is not None else list(_library())
    kinds = _fact_kinds(facts)
    tokens = _question_tokens(question)
    scored: list[KnowledgeHit] = []
    for rec in records:
        s, reasons = score_record(rec, fact_kinds=kinds, question=question, question_tokens=tokens)
        if s <= 0:
            continue
        scored.append(KnowledgeHit(record=rec, score=s, reasons=reasons))
    scored.sort(key=lambda h: (-h.score, h.record.id))
    return scored[:limit]


def format_retrieval_block(hits: list[KnowledgeHit]) -> str:
    if not hits:
        return ""
    parts = [
        "Potentially relevant conditional chess knowledge (advisory — not established truth; "
        "do not narrate a principle unless it helps answer the question after verification):"
    ]
    for h in hits:
        parts.append(h.card())
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"

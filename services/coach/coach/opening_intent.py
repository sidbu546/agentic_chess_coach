"""Deterministic opening-intent routing (Phase 7C) — no router LLM."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from .investigation import is_move_review_question

OpeningPath = Literal["direct_lookup", "conceptual_synthesis", "active_investigation", "none"]
OpeningProjection = Literal[
    "opening_identification",
    "general_opening_explanation",
    "variation_explanation",
    "variation_comparison",
    "structure_and_plan",
    "opening_recommendation",
    "position_specific_investigation",
]

# Named openings / families often asked about (deterministic alias hints).
OPENING_NAME = re.compile(
    r"\b("
    r"italian|giuoco|ruy\s*lopez|spanish|scotch|four\s*knights|"
    r"sicilian|najdorf|dragon|sveshnikov|scheveningen|accelerated|"
    r"french|caro[- ]?kann|scandinavian|pirc|modern|alekhine|"
    r"queen'?s?\s*gambit|qgd|qga|slav|semi[- ]?slav|carlsbad|"
    r"king'?s?\s*indian|gr[uü]nfeld|gruenfeld|nimzo|catalan|benoni|benko|"
    r"dutch|english|r[eé]ti|london|king'?s?\s*gambit|evans|latvian|grob"
    r")\b",
    re.I,
)

IDENTIFY = re.compile(
    r"\b(what\s+opening|which\s+opening|opening\s+is\s+this|name\s+this\s+opening|"
    r"eco\s*code|what\s+eco|called\s+this|identify\s+(?:the\s+)?opening)\b",
    re.I,
)
COMPARE = re.compile(
    r"\b(vs\.?|versus|compared\s+to|difference\s+between|differ(?:s|ence)?|"
    r"quiet\s+vs|sharp\s+vs|or\s+the)\b",
    re.I,
)
STRUCTURE_PLAN = re.compile(
    r"\b(structure|pawn\s+structure|carlsbad|minority|mar[oó]czy|iqp|isolated|"
    r"pawn\s+break|plan(?:s)?|how\s+should\s+i\s+play|both\s+sides)\b",
    re.I,
)
RECOMMEND = re.compile(
    r"\b(recommend|repertoire|what\s+should\s+i\s+play\s+against|good\s+opening\s+for|"
    r"suggest\s+an\s+opening)\b",
    re.I,
)
IDEA = re.compile(
    r"\b(idea|ideas|point\s+of|why\s+(?:is|do|does|this)|theoretical|theory|"
    r"explain\s+(?:the\s+)?(?:opening|variation|line)|what\s+is\s+the\s+\w+\s+(?:defense|defence|game|opening))\b",
    re.I,
)
INVESTIGATE = re.compile(
    r"\b(sound|unsound|sacrifice|sac\b|tactics?|tactical|blunder|mistake|"
    r"does\s+.+\s+work|can\s+(?:i|[a-z]+)\s+play|play\s+\.\.\.|pawn\s+break|"
    r"is\s+this\s+a\s+problem|unusual|is\s+.+\s+legal|refut|concrete|"
    r"deviation|left\s+theory|off[- ]book|engine|calc(?:ulate|ulation)?)\b",
    re.I,
)
EARLY_GAME_ONLY = re.compile(r"\b(opening|book\s+move|theory)\b", re.I)

# Extract "French Defence" style phrases after "about/of/in the"
REQUESTED_OPENING = re.compile(
    r"\b(?:about|of|in|for|on|regarding|explain(?:ing)?|idea\s+of|difference\s+between)\s+"
    r"(?:the\s+)?([A-Z][A-Za-z'üöäß\-]+(?:\s+[A-Za-z'üöäß\-]+){0,5}"
    r"(?:\s+(?:Defense|Defence|Game|Opening|Attack|Gambit|System|Variation))?)",
)


@dataclass(frozen=True)
class OpeningRoute:
    path: OpeningPath
    projection: OpeningProjection | None
    opening_query: str | None = None
    contrast_with: str | None = None
    reasons: tuple[str, ...] = ()
    max_skill_calls: int = 0
    allow_engine_tools: bool = False


def extract_opening_query(question: str) -> tuple[str | None, str | None]:
    """Best-effort deterministic extraction of requested opening (+ optional contrast)."""
    q = question.strip()
    # Explicit A vs B
    vs = re.search(
        r"([A-Za-z][A-Za-z'üöäß\- ]{2,40}?)\s+(?:vs\.?|versus|compared\s+to|or)\s+"
        r"(?:the\s+)?([A-Za-z][A-Za-z'üöäß\- ]{2,40})",
        q,
        re.I,
    )
    if vs and OPENING_NAME.search(vs.group(0)):
        return vs.group(1).strip(" ?."), vs.group(2).strip(" ?.")

    m = REQUESTED_OPENING.search(q)
    if m and OPENING_NAME.search(m.group(1)):
        return m.group(1).strip(" ?."), None

    # Fallback: first opening-family keyword expanded lightly
    m2 = OPENING_NAME.search(q)
    if m2:
        return m2.group(1), None
    return None, None


def route_opening_intent(question: str, *, ply_count: int | None = None) -> OpeningRoute:
    """Classify opening coaching path. Conservative: unrelated questions → none."""
    q = question.strip()
    if not q:
        return OpeningRoute("none", None, reasons=("empty",))

    # Move-review / pure tactics mentioning an opening name stay Phase 6 unless clearly opening-teaching
    move_review = is_move_review_question(q)
    has_opening_token = bool(OPENING_NAME.search(q) or EARLY_GAME_ONLY.search(q) or IDENTIFY.search(q))

    if move_review and not (IDEA.search(q) or COMPARE.search(q) or STRUCTURE_PLAN.search(q)):
        # e.g. "why was Nf5 bad in this Sicilian" → investigation, not opening essay
        if has_opening_token and INVESTIGATE.search(q):
            oq, cq = extract_opening_query(q)
            return OpeningRoute(
                "active_investigation",
                "position_specific_investigation",
                opening_query=oq,
                contrast_with=cq,
                reasons=("move_review_with_opening_context",),
                max_skill_calls=2,
                allow_engine_tools=True,
            )
        return OpeningRoute("none", None, reasons=("move_review_not_opening",))

    opening_query, contrast_with = extract_opening_query(q)

    if IDENTIFY.search(q) and not IDEA.search(q) and not COMPARE.search(q):
        return OpeningRoute(
            "direct_lookup",
            "opening_identification",
            opening_query=opening_query,
            reasons=("identify",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    if INVESTIGATE.search(q) and (has_opening_token or (ply_count is not None and ply_count <= 30)):
        # Only escalate when opening-related or still in early/openingish game
        if has_opening_token or EARLY_GAME_ONLY.search(q) or STRUCTURE_PLAN.search(q):
            return OpeningRoute(
                "active_investigation",
                "position_specific_investigation",
                opening_query=opening_query,
                contrast_with=contrast_with,
                reasons=("investigate",),
                max_skill_calls=2,
                allow_engine_tools=True,
            )

    if not has_opening_token and not EARLY_GAME_ONLY.search(q):
        return OpeningRoute("none", None, reasons=("no_opening_signal",))

    if COMPARE.search(q) and has_opening_token:
        return OpeningRoute(
            "conceptual_synthesis",
            "variation_comparison",
            opening_query=opening_query,
            contrast_with=contrast_with,
            reasons=("compare",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    if RECOMMEND.search(q):
        return OpeningRoute(
            "conceptual_synthesis",
            "opening_recommendation",
            opening_query=opening_query,
            reasons=("recommend",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    if STRUCTURE_PLAN.search(q):
        return OpeningRoute(
            "conceptual_synthesis",
            "structure_and_plan",
            opening_query=opening_query,
            contrast_with=contrast_with,
            reasons=("structure_plan",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    if IDEA.search(q) or has_opening_token:
        proj: OpeningProjection = "variation_explanation" if "variation" in q.lower() else "general_opening_explanation"
        return OpeningRoute(
            "conceptual_synthesis",
            proj,
            opening_query=opening_query,
            contrast_with=contrast_with,
            reasons=("explain",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    return OpeningRoute("none", None, reasons=("fallback_none",))

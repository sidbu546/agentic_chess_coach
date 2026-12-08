"""Deterministic opening-intent routing (Phase 7C/8E) — no router LLM.

Phase 8E: catalog-backed opening recognition + topic inheritance for follow-ups.
Does not expand a hardcoded Vienna/special-case name list.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from .investigation import is_move_review_question
from .opening_catalog import question_mentions_catalog_opening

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

# Compact family hints for fast regex (not exhaustive — catalog fills gaps).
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
    r"\b(sound|unsound|sacrifice|sac\b|tactics?|tactical|blunder|mistake|trap|"
    r"does\s+.+\s+work|can\s+(?:i|[a-z]+)\s+play|play\s+\.\.\.|pawn\s+break|"
    r"is\s+this\s+a\s+problem|unusual|is\s+.+\s+legal|refut|concrete|"
    r"deviation|left\s+theory|off[- ]book|engine|calc(?:ulate|ulation)?)\b",
    re.I,
)
EARLY_GAME_ONLY = re.compile(r"\b(opening|book\s+move|theory|gambit)\b", re.I)

# Follow-ups that inherit conversational opening topic (Phase 8E).
OPENING_FOLLOWUP = re.compile(
    r"\b("
    r"another\s+(?:trap|variation|line|gambit|idea|way|example)|"
    r"different\s+(?:trap|variation|line|idea)|"
    r"instead(?:\s+of)?|"
    r"what\s+if\s+they\s+accept|"
    r"what\s+instead|"
    r"how\s+should\s+(?:black|white)\s+defend|"
    r"go\s+back|"
    r"that\s+variation|"
    r"previous\s+(?:example|line|trap)|"
    r"show\s+me\s+another|"
    r"what\s+else|"
    r"accepted\s+the\s+pawn|"
    r"after\s+(?:black|white)\s+accept"
    r")\b",
    re.I,
)

# Strongly position-local — do not inherit opening topic over displayed board.
POSITION_LOCAL = re.compile(
    r"\b("
    r"best\s+move\s+here|what(?:'?s| is)\s+the\s+best\s+move|"
    r"in\s+this\s+position|on\s+the\s+board|right\s+now|"
    r"my\s+last\s+move|was\s+that\s+a\s+mistake|"
    r"who\s+is\s+better\s+here|evaluate\s+this"
    r")\b",
    re.I,
)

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
    prefer_branch_ply: int | None = None


def _has_opening_signal(question: str) -> bool:
    if OPENING_NAME.search(question) or EARLY_GAME_ONLY.search(question) or IDENTIFY.search(question):
        return True
    return question_mentions_catalog_opening(question) is not None


def extract_opening_query(question: str) -> tuple[str | None, str | None]:
    """Best-effort deterministic extraction of requested opening (+ optional contrast)."""
    q = question.strip()
    vs = re.search(
        r"([A-Za-z][A-Za-z'üöäß\- ]{2,40}?)\s+(?:vs\.?|versus|compared\s+to|or)\s+"
        r"(?:the\s+)?([A-Za-z][A-Za-z'üöäß\- ]{2,40})",
        q,
        re.I,
    )
    if vs and (_has_opening_signal(vs.group(0)) or OPENING_NAME.search(vs.group(0))):
        return vs.group(1).strip(" ?."), vs.group(2).strip(" ?.")

    m = REQUESTED_OPENING.search(q)
    if m and (_has_opening_signal(m.group(1)) or OPENING_NAME.search(m.group(1))):
        return m.group(1).strip(" ?."), None

    m2 = OPENING_NAME.search(q)
    if m2:
        # Prefer fuller catalog phrase when available
        cat = question_mentions_catalog_opening(q)
        return (cat or m2.group(1)), None

    cat = question_mentions_catalog_opening(q)
    if cat:
        return cat, None
    return None, None


def route_opening_intent(
    question: str,
    *,
    ply_count: int | None = None,
    inherited_opening_query: str | None = None,
    inherited_branch_ply: int | None = None,
) -> OpeningRoute:
    """Classify opening coaching path. Conservative: unrelated questions → none."""
    q = question.strip()
    if not q:
        return OpeningRoute("none", None, reasons=("empty",))

    # Explicit board-local questions win over topic inheritance.
    if POSITION_LOCAL.search(q) and not OPENING_FOLLOWUP.search(q) and not _has_opening_signal(q):
        return OpeningRoute("none", None, reasons=("position_local",))

    move_review = is_move_review_question(q)
    has_opening_token = _has_opening_signal(q)
    followup = bool(OPENING_FOLLOWUP.search(q))
    inherit = bool(inherited_opening_query) and followup and not POSITION_LOCAL.search(q)

    if move_review and not (IDEA.search(q) or COMPARE.search(q) or STRUCTURE_PLAN.search(q) or followup):
        if has_opening_token and INVESTIGATE.search(q):
            oq, cq = extract_opening_query(q)
            return OpeningRoute(
                "active_investigation",
                "position_specific_investigation",
                opening_query=oq or inherited_opening_query,
                contrast_with=cq,
                reasons=("move_review_with_opening_context",),
                max_skill_calls=2,
                allow_engine_tools=True,
                prefer_branch_ply=inherited_branch_ply if inherit else None,
            )
        return OpeningRoute("none", None, reasons=("move_review_not_opening",))

    opening_query, contrast_with = extract_opening_query(q)
    # Prefer inherited topic on follow-ups when extraction is missing or too generic.
    if inherit:
        if not opening_query or (opening_query and len(opening_query) < 8 and inherited_opening_query):
            opening_query = inherited_opening_query

    if IDENTIFY.search(q) and not IDEA.search(q) and not COMPARE.search(q):
        return OpeningRoute(
            "direct_lookup",
            "opening_identification",
            opening_query=opening_query,
            reasons=("identify",),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    # Trap / another-variation style questions → active investigation at a branch when possible.
    if (INVESTIGATE.search(q) or followup) and (has_opening_token or inherit or EARLY_GAME_ONLY.search(q) or "trap" in q.lower()):
        if has_opening_token or inherit or EARLY_GAME_ONLY.search(q) or followup:
            return OpeningRoute(
                "active_investigation",
                "position_specific_investigation",
                opening_query=opening_query,
                contrast_with=contrast_with,
                reasons=("investigate_followup",) if followup or inherit else ("investigate",),
                max_skill_calls=2,
                allow_engine_tools=True,
                prefer_branch_ply=inherited_branch_ply if (followup or inherit) else None,
            )

    if not has_opening_token and not EARLY_GAME_ONLY.search(q) and not inherit:
        return OpeningRoute("none", None, reasons=("no_opening_signal",))

    if COMPARE.search(q) and (has_opening_token or inherit):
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

    if IDEA.search(q) or has_opening_token or inherit:
        proj: OpeningProjection = "variation_explanation" if "variation" in q.lower() or followup else "general_opening_explanation"
        return OpeningRoute(
            "conceptual_synthesis",
            proj,
            opening_query=opening_query,
            contrast_with=contrast_with,
            reasons=("explain_inherit",) if inherit else ("explain",),
            max_skill_calls=0,
            allow_engine_tools=False,
            prefer_branch_ply=inherited_branch_ply if inherit else None,
        )

    return OpeningRoute("none", None, reasons=("fallback_none",))

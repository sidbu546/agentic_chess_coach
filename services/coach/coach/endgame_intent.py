"""Deterministic endgame-intent routing (Phase 8C) — no router LLM.

Paths (policy variants of the main coach loop, not agents):
  A factual_direct          — terminal/material/exact WDL when it fully answers
  B conceptual_technique    — teach techniques; no TB/Stockfish by default
  C tablebase_supported     — exact outcome / preserve / compare with TB
  D engine_assisted         — selective Phase 6 skills when TB insufficient
  none                      — not an endgame coaching question
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from .investigation import is_move_review_question
from .opening_intent import OpeningRoute, route_opening_intent

EndgamePath = Literal[
    "factual_direct",
    "conceptual_technique",
    "tablebase_supported",
    "engine_assisted",
    "none",
]
EndgameProjection = Literal[
    "material_factual",
    "general_technique",
    "named_theoretical",
    "position_technique",
    "outcome_inquiry",
    "candidate_comparison",
    "defensive_technique",
    "endgame_transition",
]

TECHNIQUE_NAME = re.compile(
    r"\b("
    r"lucena|philidor|vancura|opposition|key\s*squares?|outflank(?:ing)?|"
    r"square\s*rule|rule\s*of\s*(?:the\s*)?square|"
    r"wrong[- ]?(?:coloured|colored)?\s*bishop|rook\s*pawn|"
    r"king\s+and\s+(?:queen|rook)\s+mate|queen\s+mate|rook\s+mate|"
    r"(?:check)?mate\s+with\s+(?:a\s+)?(?:king\s+and\s+)?(?:queen|rook|bishop|knight)|"
    r"two[- ]bishop\s+mate|bishop\s+and\s+knight\s+mate|"
    r"triangulat(?:e|ion)|corresponding\s+squares?|"
    r"connected\s+passed|outside\s+passed|fortress|"
    r"KQK|KRK|KPK|KBBK|KBNK|KRPv?KR"
    r")\b",
    re.I,
)
ENDGAME_DOMAIN = re.compile(
    r"\b(endgame|ending|tablebase|syzygy|"
    r"pawn\s+ending|rook\s+ending|minor[- ]piece\s+ending|"
    r"promote|promotion|passed\s+pawn|breakthrough|"
    r"cutoff|cut\s+off|bridge[- ]?build)\b",
    re.I,
)
FACTUAL = re.compile(
    r"\b("
    r"is\s+(?:this|it)\s+(?:checkmate|stalemate|mate|a\s+draw|drawn)|"
    r"checkmate\?|stalemate\?|"
    r"what\s+(?:is\s+)?(?:the\s+)?material|"
    r"how\s+much\s+material|"
    r"(?:exact\s+)?(?:tablebase|syzygy)\s+(?:wdl|result|outcome|classification)|"
    r"is\s+(?:this|it)\s+(?:a\s+)?(?:win|draw|loss)\b|"
    r"theoretical\s+(?:result|outcome|evaluation)"
    r")\b",
    re.I,
)
WHY_HOW = re.compile(
    r"\b(why|how\s+(?:do|does|to|can|should)|teach|explain|what\s+is|"
    r"technique|method|plan|milestone|objective|defend(?:ing|er|se)?|"
    r"learn|show\s+me)\b",
    re.I,
)
OUTCOME_TB = re.compile(
    r"\b("
    r"tablebase|syzygy|wdl|dtz|dtm|"
    r"preserve(?:s|d)?\s+(?:the\s+)?(?:win|draw)|"
    r"forfeit(?:s|ed)?\s+(?:the\s+)?(?:win|draw)|"
    r"winning\s+moves?|drawing\s+moves?|"
    r"only\s+(?:winning\s+)?move|"
    r"theoretical\s+(?:win|draw|loss)|"
    r"exact\s+(?:result|outcome)|"
    r"which\s+moves?\s+(?:preserve|keep|maintain|win|draw)"
    r")\b",
    re.I,
)
DEFENSE = re.compile(
    r"\b(defend|defensive|hold(?:ing)?\s+(?:the\s+)?draw|philidor|"
    r"checking\s+distance|side\s+checks?|rear\s+checks?|stalemate\s+trap)\b",
    re.I,
)
ENGINE_NEED = re.compile(
    r"\b("
    r"tactic|tactical|blunder|mistake|hanging|check|"
    r"calculate|concrete|engine|stockfish|"
    r"why\s+(?:was|is)\s+.+\s+(?:bad|wrong|better)|"
    r"should\s+i\s+play|best\s+move|compare"
    r")\b",
    re.I,
)
TEACH_GENERAL = re.compile(
    r"\b(teach|explain|what\s+is|how\s+does|how\s+do\s+i|learn|"
    r"show\s+me\s+(?:how|the)|ideas?\s+behind)\b",
    re.I,
)
COMPLEX_INVESTIGATION = re.compile(
    r"\b("
    r"convert(?:ing|sion)?|how\s+(?:do\s+i|to)\s+win|"
    r"competing\s+plans?|which\s+plan|king\s+activit|"
    r"should\s+i\s+(?:exchange|trade|simplify|swap)|"
    r"liquidat(?:e|ion)|transition\s+(?:to|into)|"
    r"fortress|blockade|breakthrough|"
    r"defensive\s+resource|how\s+(?:do\s+i|to)\s+hold|"
    r"pawn\s+race|passed\s+pawn\s+plan|"
    r"bridge[- ]?build|checking\s+resource"
    r")\b",
    re.I,
)
IS_THIS_PATTERN = re.compile(
    r"\b(is\s+(?:this|my\s+position|the\s+position)\s+(?:a\s+)?|"
    r"are\s+we\s+in\s+(?:a\s+)?|do\s+i\s+have\s+(?:a\s+)?)\b",
    re.I,
)


@dataclass(frozen=True)
class EndgameRoute:
    path: EndgamePath
    projection: EndgameProjection | None
    technique_query: str | None = None
    position_id: str | None = None
    reasons: tuple[str, ...] = ()
    max_skill_calls: int = 0
    allow_engine_tools: bool = False
    include_tablebase: bool = False
    include_candidates: bool = False
    # When True, Path A may answer from position/TB without LLM if evidence suffices.
    factual_complete: bool = False


def extract_technique_query(question: str) -> str | None:
    m = TECHNIQUE_NAME.search(question)
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(1).strip().lower())


def _piece_count_from_fen(fen: str | None) -> int | None:
    if not fen:
        return None
    board = fen.split()[0]
    return sum(1 for c in board if c.isalpha())


def route_endgame_intent(
    question: str,
    *,
    fen: str | None = None,
    game_over: bool | None = None,
    status_state: str | None = None,
) -> EndgameRoute:
    """Classify endgame coaching path. Conservative: unrelated questions → none."""
    q = question.strip()
    if not q:
        return EndgameRoute("none", None, reasons=("empty",))

    tech = extract_technique_query(q)
    has_endgame = bool(TECHNIQUE_NAME.search(q) or ENDGAME_DOMAIN.search(q))
    piece_count = _piece_count_from_fen(fen)
    low_material = piece_count is not None and piece_count <= 7
    move_review = is_move_review_question(q)

    # Terminal factual — only when the question is about the terminal fact itself.
    if game_over and FACTUAL.search(q) and not WHY_HOW.search(q):
        return EndgameRoute(
            "factual_direct",
            "material_factual",
            reasons=("terminal_factual", status_state or "game_over"),
            factual_complete=True,
        )

    # Exact classification questions ("what is the tablebase result?") are factual even if
    # they contain "what is" — that phrase alone is not technique teaching.
    exact_classification = bool(
        re.search(
            r"\b(?:exact\s+)?(?:tablebase|syzygy)\s+(?:wdl|result|outcome|classification)\b|"
            r"\b(?:theoretical|exact)\s+(?:result|outcome|evaluation)\b|"
            r"\bwhat\s+is\s+the\s+(?:exact\s+)?(?:tablebase|syzygy|wdl)\b",
            q,
            re.I,
        )
    )
    if exact_classification and not re.search(r"\b(why|how\s+to|teach|technique|explain\s+how)\b", q, re.I):
        return EndgameRoute(
            "factual_direct",
            "outcome_inquiry",
            technique_query=tech,
            reasons=("factual_outcome",),
            include_tablebase=True,
            factual_complete=True,
        )

    # Pure material / mate / stalemate without why/how teaching.
    if FACTUAL.search(q) and not WHY_HOW.search(q):
        if OUTCOME_TB.search(q) or re.search(r"\b(?:win|draw|loss)\b", q, re.I):
            return EndgameRoute(
                "factual_direct",
                "outcome_inquiry",
                technique_query=tech,
                reasons=("factual_outcome",),
                include_tablebase=True,
                factual_complete=True,
            )
        if re.search(r"\bmaterial\b", q, re.I) or re.search(r"\b(?:checkmate|stalemate)\b", q, re.I):
            return EndgameRoute(
                "factual_direct",
                "material_factual",
                reasons=("factual_material_or_terminal",),
                factual_complete=True,
            )

    # Complex conversion / defense / transition / fortress — before generic teaching routes.
    # Do not auto-route every endgame here; require an investigation signal.
    if COMPLEX_INVESTIGATION.search(q) and (has_endgame or low_material or tech):
        if re.search(r"\b(exchange|trade|simplify|swap|liquidat)\b", q, re.I):
            proj_c: EndgameProjection = "endgame_transition"
        elif DEFENSE.search(q) or re.search(r"\b(hold|fortress|blockade)\b", q, re.I):
            proj_c = "defensive_technique"
        else:
            proj_c = "position_technique"
        return EndgameRoute(
            "engine_assisted",
            proj_c,
            technique_query=tech,
            reasons=("complex_endgame_investigation",),
            include_tablebase=bool(low_material),
            include_candidates=True,
            max_skill_calls=2,
            allow_engine_tools=True,
        )

    # "Is this Lucena?" → position-specific, not unconditional teaching swap.
    if tech and IS_THIS_PATTERN.search(q) and not TEACH_GENERAL.search(q):
        return EndgameRoute(
            "tablebase_supported" if low_material else "conceptual_technique",
            "named_theoretical",
            technique_query=tech,
            reasons=("is_this_named_pattern",),
            include_tablebase=bool(low_material),
            max_skill_calls=0,
            allow_engine_tools=False,
        )

    # Teach technique generally (even on unrelated board).
    if tech and TEACH_GENERAL.search(q) and not IS_THIS_PATTERN.search(q):
        proj: EndgameProjection = "defensive_technique" if DEFENSE.search(q) else "general_technique"
        return EndgameRoute(
            "conceptual_technique",
            proj,
            technique_query=tech,
            reasons=("teach_general_technique",),
            include_tablebase=False,
        )

    # Apparent progress vs outcome — prefer TB/engine comparison when low material or endgame signal.
    if re.search(r"\b(looks?\s+like\s+progress|geometric\s+progress|milestone)\b", q, re.I) and (
        has_endgame or low_material
    ):
        return EndgameRoute(
            "engine_assisted" if low_material else "tablebase_supported",
            "candidate_comparison",
            technique_query=tech,
            reasons=("progress_vs_outcome",),
            include_tablebase=True,
            include_candidates=True,
            max_skill_calls=2 if low_material else 0,
            allow_engine_tools=bool(low_material),
        )

    # Tablebase-supported concrete questions.
    if OUTCOME_TB.search(q) or (has_endgame and re.search(r"\b(preserve|forfeit|winning move|only move)\b", q, re.I)):
        return EndgameRoute(
            "tablebase_supported",
            "candidate_comparison" if move_review or re.search(r"\b(which|compare|alternative)\b", q, re.I) else "outcome_inquiry",
            technique_query=tech,
            reasons=("tablebase_question",),
            include_tablebase=True,
            include_candidates=bool(move_review or re.search(r"\b(which|compare|moves?)\b", q, re.I)),
            max_skill_calls=1,
            allow_engine_tools=False,
        )

    # Move review in endgame — require endgame signal, or low-material + explicit move critique.
    # Do not treat every "who is better?" in a sparse position as endgame coaching.
    explicit_move_critique = bool(
        re.search(
            r"\b(mistake|blunder|inaccuracy|wrong|was\s+\S+\s+bad|should\s+i\s+play|why\s+was)\b",
            q,
            re.I,
        )
    )
    if move_review and (has_endgame or (low_material and explicit_move_critique)):
        return EndgameRoute(
            "engine_assisted",
            "candidate_comparison",
            technique_query=tech,
            reasons=("move_review_endgame",),
            include_tablebase=bool(low_material),
            include_candidates=True,
            max_skill_calls=2,
            allow_engine_tools=True,
        )

    # Engine need with endgame signal (not low-material alone).
    if ENGINE_NEED.search(q) and has_endgame:
        return EndgameRoute(
            "engine_assisted",
            "position_technique",
            technique_query=tech,
            reasons=("engine_assisted_endgame",),
            include_tablebase=bool(low_material and OUTCOME_TB.search(q)),
            max_skill_calls=2,
            allow_engine_tools=True,
        )

    # Conceptual endgame teaching without forcing TB.
    if has_endgame and (TEACH_GENERAL.search(q) or WHY_HOW.search(q) or DEFENSE.search(q)):
        proj = "defensive_technique" if DEFENSE.search(q) else (
            "position_technique" if low_material and not TEACH_GENERAL.search(q) else "general_technique"
        )
        # Do not classify every low-material board as teaching request without signal — already gated by has_endgame.
        return EndgameRoute(
            "conceptual_technique",
            proj,
            technique_query=tech,
            reasons=("conceptual_endgame",),
            include_tablebase=False,
        )

    # Position-technique when low material AND explicit endgame/technique signal only.
    if low_material and tech:
        return EndgameRoute(
            "conceptual_technique",
            "position_technique",
            technique_query=tech,
            reasons=("low_material_named_technique",),
            include_tablebase=False,
        )

    return EndgameRoute("none", None, reasons=("no_endgame_signal",))


def resolve_domain_routes(
    question: str,
    *,
    fen: str | None = None,
    ply_count: int | None = None,
    game_over: bool | None = None,
    status_state: str | None = None,
    opening_enabled: bool = True,
    endgame_enabled: bool = True,
    inherited_opening_query: str | None = None,
    inherited_branch_ply: int | None = None,
) -> tuple[OpeningRoute, EndgameRoute, str]:
    """Pick opening vs endgame vs neither based on question evidence, not fixed domain priority.

    Returns (opening_route, endgame_route, active_domain) where active_domain is
    ``opening`` | ``endgame`` | ``both`` | ``neither``.
    ``both`` is rare: mixed questions keep both prefetches when each has a real path.
    """
    opening = (
        route_opening_intent(
            question,
            ply_count=ply_count,
            inherited_opening_query=inherited_opening_query,
            inherited_branch_ply=inherited_branch_ply,
        )
        if opening_enabled
        else OpeningRoute("none", None, reasons=("disabled",))
    )
    endgame = (
        route_endgame_intent(question, fen=fen, game_over=game_over, status_state=status_state)
        if endgame_enabled
        else EndgameRoute("none", None, reasons=("disabled",))
    )

    o_on = opening.path != "none"
    e_on = endgame.path != "none"
    if not o_on and not e_on:
        return opening, endgame, "neither"
    if o_on and not e_on:
        return opening, endgame, "opening"
    if e_on and not o_on:
        return opening, endgame, "endgame"

    # Both activated — prefer the domain the question actually needs.
    q = question.lower()
    endgame_weight = sum(bool(p.search(q)) for p in (TECHNIQUE_NAME, ENDGAME_DOMAIN, OUTCOME_TB))
    opening_weight = 1 if opening.opening_query else 0
    if "opening" in q or "eco" in q:
        opening_weight += 2
    if "endgame" in q or "ending" in q or "tablebase" in q:
        endgame_weight += 2

    # Named endgame techniques beat same-named openings (e.g. Philidor technique vs Philidor Defence).
    if TECHNIQUE_NAME.search(q) and endgame_weight >= opening_weight:
        return OpeningRoute("none", None, reasons=("technique_name_precedence",)), endgame, "endgame"

    # Mixed: keep both when teaching opening ideas while asking an endgame fact, etc.
    if WHY_HOW.search(q) and endgame_weight >= 1 and opening_weight >= 1:
        return opening, endgame, "both"

    if endgame_weight > opening_weight:
        return OpeningRoute("none", None, reasons=("deferred_to_endgame",)), endgame, "endgame"
    if opening_weight > endgame_weight:
        return opening, EndgameRoute("none", None, reasons=("deferred_to_opening",)), "opening"
    return opening, EndgameRoute("none", None, reasons=("opening_tie_break",)), "opening"

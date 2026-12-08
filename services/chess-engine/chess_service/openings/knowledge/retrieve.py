"""Deterministic concept retrieval with hard applicability gates."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Sequence

import chess

from ..graph import OpeningGraph, get_graph
from ..identity import OpeningCatalogState, identify_opening
from .families import families_for_opening_name
from .library_v1 import get_concept_library
from .schema import OpeningConcept
from .structures import StructureMatch, recognize_structures


@dataclass
class ConceptDecision:
    concept: OpeningConcept
    status: str  # applicable | future_typical | suppressed | inactive
    reasons: list[str] = field(default_factory=list)
    band: str = ""

    def to_wire(self, *, compact: bool = True) -> dict[str, Any]:
        return {
            "status": self.status,
            "reasons": self.reasons,
            "concept": self.concept.to_wire(compact=compact),
        }


def _tokens(question: str | None) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9']+", (question or "").lower()) if len(t) > 2}


def _family_ids_from_state(state: OpeningCatalogState) -> list[str]:
    ids: list[str] = []
    for h in state.exact_identities + (
        [state.last_historical_match] if state.last_historical_match else []
    ):
        if not h:
            continue
        for fid in families_for_opening_name(h.name, h.eco):
            if fid not in ids:
                ids.append(fid)
    return ids


def _variation_name_haystack(state: OpeningCatalogState) -> str:
    parts = [h.name for h in state.exact_identities]
    if state.last_historical_match:
        parts.append(state.last_historical_match.name)
    return " | ".join(parts)


def evaluate_concept(
    concept: OpeningConcept,
    *,
    state: OpeningCatalogState,
    structure_ids: set[str],
    family_ids: Sequence[str],
    question: str | None,
) -> ConceptDecision:
    reasons: list[str] = []
    tokens = _tokens(question)

    # Hard structure requirements (current-board band especially)
    if concept.required_structure_ids:
        missing = [s for s in concept.required_structure_ids if s not in structure_ids]
        if missing:
            return ConceptDecision(
                concept,
                "suppressed",
                reasons=[f"hard required structures missing: {missing}"],
                band=concept.applicability_band,
            )
        reasons.append("required structures present")

    if concept.forbidden_structure_ids:
        hit = [s for s in concept.forbidden_structure_ids if s in structure_ids]
        if hit:
            return ConceptDecision(
                concept,
                "suppressed",
                reasons=[f"forbidden structures present: {hit}"],
                band=concept.applicability_band,
            )

    # Soft activation signals
    fam_hit = bool(set(concept.family_ids) & set(family_ids))
    if fam_hit:
        reasons.append("family association")

    hay = _variation_name_haystack(state).casefold()
    # Normalize umlauts for catalog spellings (Grünfeld / Gruenfeld).
    hay_norm = hay.replace("ü", "ue").replace("ö", "oe").replace("ä", "ae")
    var_hit = False
    for substr in concept.variation_name_substrings:
        s = substr.casefold().replace("ü", "ue").replace("ö", "oe").replace("ä", "ae")
        if s in hay or s in hay_norm:
            var_hit = True
            break
    if var_hit:
        reasons.append("variation name match")

    struct_soft = bool(set(concept.structure_ids) & structure_ids)
    if struct_soft:
        reasons.append("structure id overlap")

    tag_hit = [t for t in concept.question_tags if t.casefold() in (question or "").casefold() or t.casefold() in tokens]
    if tag_hit:
        reasons.append("question tags: " + ",".join(tag_hit[:4]))

    # Variation cards: family alone is never enough. Prefer specific name substrings.
    # Tags require family agreement so "sveshnikov" does not fire on unrelated openings.
    # Structure overlap may activate variation cards that explicitly bind structure_ids.
    if concept.scope == "variation":
        if var_hit:
            activated = True
        elif tag_hit and (fam_hit or not concept.family_ids):
            activated = True
        elif tag_hit and any(len(t) >= 7 or " " in t for t in tag_hit):
            # Specific tags (e.g. "carlsbad") may teach variation ideas before family identity resolves.
            activated = True
            reasons.append("specific variation tags")
        elif struct_soft and concept.structure_ids and (fam_hit or not concept.family_ids):
            activated = True
            reasons.append("structure binding")
        else:
            activated = False
    elif concept.scope == "opening_family":
        # Family cards need resolved family membership. Tag-only activation is limited to
        # specific multi-word / long tags (not generic tokens like "gambit").
        activated = fam_hit
        if not activated and tag_hit:
            specific = [t for t in tag_hit if (" " in t) or ("'" in t) or len(t) >= 8]
            activated = bool(specific)
            if activated:
                reasons.append("specific question tags without family yet")
    elif concept.scope == "structure" and concept.family_ids:
        # Soft e4/e5 shell must not pull Italian/Spanish plans onto unrelated open games.
        activated = fam_hit or var_hit or bool(tag_hit)
    elif concept.required_structure_ids:
        activated = True  # already passed hard gate
    else:
        activated = fam_hit or var_hit or struct_soft or bool(tag_hit) or concept.scope == "general"

    if not activated:
        return ConceptDecision(concept, "inactive", reasons=["no activation signal"], band=concept.applicability_band)

    if concept.applicability_band == "future_typical" and concept.required_structure_ids == []:
        # Future plans may activate from family even without structure yet
        if fam_hit or var_hit or tag_hit:
            return ConceptDecision(concept, "future_typical", reasons=reasons or ["future typical from family/tags"], band="future_typical")

    if concept.applicability_band == "current_board" and concept.required_structure_ids:
        return ConceptDecision(concept, "applicable", reasons=reasons, band="current_board")

    if concept.applicability_band == "opening_description":
        return ConceptDecision(concept, "applicable", reasons=reasons, band="opening_description")

    if concept.applicability_band == "future_typical":
        return ConceptDecision(concept, "future_typical", reasons=reasons, band="future_typical")

    return ConceptDecision(concept, "applicable", reasons=reasons, band=concept.applicability_band)


def retrieve_concepts(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
    question: str | None = None,
    board: chess.Board | None = None,
    state: OpeningCatalogState | None = None,
    graph: OpeningGraph | None = None,
    limit: int = 12,
) -> dict[str, Any]:
    graph = graph or get_graph()
    state = state or identify_opening(fen=fen, sans=sans, graph=graph)
    if board is None:
        if sans is not None:
            from ..graph import replay_sans

            board, _ = replay_sans(sans)
        elif fen:
            board = chess.Board(fen)
        else:
            board = chess.Board(state.fen)

    structures = recognize_structures(board)
    # Soft overlap may use any match_kind; hard current-board gates need exact.
    structure_ids = {m.structure_id for m in structures}
    exact_structure_ids = {m.structure_id for m in structures if m.match_kind == "exact"}
    family_ids = _family_ids_from_state(state)

    decisions: list[ConceptDecision] = []
    for concept in get_concept_library():
        hard_ids = (
            exact_structure_ids
            if concept.applicability_band == "current_board" and concept.required_structure_ids
            else structure_ids
        )
        decisions.append(
            evaluate_concept(
                concept,
                state=state,
                structure_ids=hard_ids if concept.required_structure_ids else structure_ids,
                family_ids=family_ids,
                question=question,
            )
        )

    applicable = [d for d in decisions if d.status in {"applicable", "future_typical"}]
    suppressed = [d for d in decisions if d.status == "suppressed"]

    # Prefer variation > structure current > family description > future
    def rank(d: ConceptDecision) -> tuple:
        scope_rank = {"variation": 0, "structure": 1, "opening_family": 2, "conditional_plan": 1, "general": 3}.get(
            d.concept.scope, 9
        )
        band_rank = {"current_board": 0, "opening_description": 1, "future_typical": 2}.get(d.band, 9)
        return (scope_rank, band_rank, d.concept.id)

    applicable_sorted = sorted(applicable, key=rank)[:limit]

    return {
        "family_ids": family_ids,
        "structures": [m.to_wire() for m in structures],
        "applicable": [d.to_wire() for d in applicable_sorted],
        "suppressed": [d.to_wire() for d in suppressed[:8]],
        "library_size": len(get_concept_library()),
        "notes": [
            "Hard required_structure_ids cannot be overridden by tags/family.",
            "future_typical concepts describe possible later structures/plans, not current facts.",
        ],
    }

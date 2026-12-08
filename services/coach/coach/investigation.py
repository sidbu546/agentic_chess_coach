"""Phase 6B: lightweight per-request investigation state and policy helpers.

Operational only — no private chain-of-thought. Distinguishes observed relationships,
proposed mechanisms, required evidence, and supported vs unresolved conclusions.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .board_text import describe_fact

MOVE_REVIEW = re.compile(
    r"\b(why|better|worse|compare|versus|\bvs\b|instead|mistake|blunder|inaccuracy|"
    r"strongest|best move|should i play|between .+ and|what was wrong|how does it compare|"
    r"meaningful difference|preference)\b",
    re.I,
)

# Relationship fact kinds already available from /v1/position (deterministic Core).
RELATIONSHIP_KINDS = frozenset({"pin", "hanging", "check", "xray", "open_file", "semi_open_file"})


# Hypothesis lifecycle (audit metadata — not verified player-facing truth by itself).
HYPOTHESIS_STATUSES = frozenset(
    {
        "proposed",
        "investigation_pending",
        "supporting_observations",
        "contradictory_observations",
        "supported_in_scope",
        "refuted",
        "unresolved",
    }
)


@dataclass
class HypothesisRecord:
    """Concise operational hypothesis for auditing — not player-facing CoT."""

    id: str
    mechanism: str
    status: str  # see HYPOTHESIS_STATUSES
    evidence_refs: list[str] = field(default_factory=list)
    knowledge_ids: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class InvestigationState:
    question: str
    fen: str  # displayed board FEN (UI); not necessarily the active investigation root
    hypotheses: list[HypothesisRecord] = field(default_factory=list)
    # Cache keys MUST include FEN — same UCI in different positions must not collide (Phase 8E).
    reviews: dict[str, dict[str, Any]] = field(default_factory=dict)  # f"{fen}|{uci}" → payload
    analyzes: int = 0
    compares: int = 0
    explores: int = 0
    relationship_inspects: int = 0
    knowledge_consults: int = 0
    threat_analyses: int = 0
    tactical_mechanisms: int = 0
    strategic_analyses: int = 0
    reuse_notes: list[str] = field(default_factory=list)
    knowledge_retrieved: list[str] = field(default_factory=list)
    knowledge_ignored: list[str] = field(default_factory=list)
    # Phase 8E multi-position
    active_position_id: str = "displayed"
    position_notes: list[str] = field(default_factory=list)
    # Phase 7C opening-mode budgets
    opening_path: str | None = None
    opening_fetches: int = 0
    opening_max_fetches: int = 1
    opening_skill_calls: int = 0
    opening_max_skill_calls: int = 2
    opening_budget_notes: list[str] = field(default_factory=list)
    # Phase 8C endgame-mode budgets (shared request-level; nested TB reuses ProbeBudget server-side)
    endgame_path: str | None = None
    endgame_fetches: int = 0
    endgame_max_fetches: int = 1
    endgame_tb_probes: int = 0
    endgame_max_tb_probes: int = 4
    endgame_skill_calls: int = 0
    endgame_max_skill_calls: int = 2
    endgame_budget_notes: list[str] = field(default_factory=list)
    endgame_escalations: list[str] = field(default_factory=list)
    endgame_escalation_granted: bool = False
    tablebase_cache: dict[str, dict[str, Any]] = field(default_factory=dict)  # fen → probe body

    def opening_skill_allowed(self) -> bool:
        """Enforce opening-mode skill budgets.

        - ``direct_lookup``: never
        - ``conceptual_synthesis``: only when ``opening_max_skill_calls > 0`` (bounded escalation)
        - ``active_investigation``: up to ``opening_max_skill_calls``
        - unset/none: no opening-specific gate
        """
        if self.opening_path in {None, "none"}:
            return True
        if self.opening_path == "direct_lookup":
            return False
        if self.opening_path == "conceptual_synthesis" and self.opening_max_skill_calls <= 0:
            return False
        if self.opening_skill_calls >= self.opening_max_skill_calls:
            self.opening_budget_notes.append("opening skill budget exhausted")
            return False
        return True

    def record_opening_skill(self, name: str) -> None:
        self.opening_skill_calls += 1
        self.opening_budget_notes.append(f"skill:{name}")

    def endgame_skill_allowed(self) -> bool:
        """Enforce endgame-mode skill budgets.

        - ``factual_direct`` / ``conceptual_technique``: only after explicit escalation grant
        - ``tablebase_supported``: skills only if escalated or max_skill_calls > 0
        - ``engine_assisted``: up to endgame_max_skill_calls
        - unset/none: no endgame-specific gate
        """
        if self.endgame_path in {None, "none"}:
            return True
        if self.endgame_path == "factual_direct" and not self.endgame_escalation_granted:
            return False
        if self.endgame_path == "conceptual_technique" and self.endgame_max_skill_calls <= 0 and not self.endgame_escalation_granted:
            return False
        if self.endgame_skill_calls >= self.endgame_max_skill_calls:
            self.endgame_budget_notes.append("endgame skill budget exhausted")
            return False
        return True

    def record_endgame_skill(self, name: str) -> None:
        self.endgame_skill_calls += 1
        self.endgame_budget_notes.append(f"skill:{name}")

    def grant_endgame_escalation(self, reason: str, *, skill_calls: int = 1) -> bool:
        """Bounded one-shot escalation; refuses loops / empty reasons / exhausted budgets."""
        if not reason or not reason.strip():
            self.endgame_budget_notes.append("escalation refused: empty reason")
            return False
        if self.endgame_escalation_granted:
            self.endgame_budget_notes.append("escalation refused: already granted")
            return False
        if len(self.endgame_escalations) >= 1:
            self.endgame_budget_notes.append("escalation refused: loop guard")
            return False
        # Provisional concept flags alone are not sufficient — caller must pass a concrete reason code.
        provisional_only = reason.strip().lower() in {
            "provisional",
            "needs_live_investigation",
            "uncertain",
        }
        if provisional_only:
            self.endgame_budget_notes.append("escalation refused: provisional flag alone")
            return False
        self.endgame_escalation_granted = True
        self.endgame_escalations.append(reason.strip()[:200])
        self.endgame_max_skill_calls = max(self.endgame_max_skill_calls, max(1, skill_calls))
        self.endgame_budget_notes.append(f"escalation_granted:{reason.strip()[:120]}")
        return True

    def tb_probe_allowed(self) -> bool:
        if self.endgame_tb_probes >= self.endgame_max_tb_probes:
            self.endgame_budget_notes.append("tablebase probe budget exhausted")
            return False
        return True

    def record_tb_probe(self, fen_key: str, note: str = "") -> None:
        self.endgame_tb_probes += 1
        self.endgame_budget_notes.append(note or f"tb_probe:{fen_key[:24]}")

    def note_hypothesis(
        self,
        mechanism: str,
        status: str = "proposed",
        evidence_refs: list[str] | None = None,
        note: str = "",
        knowledge_ids: list[str] | None = None,
    ) -> HypothesisRecord:
        if status not in HYPOTHESIS_STATUSES:
            status = "proposed"
        hid = f"h{len(self.hypotheses)}"
        rec = HypothesisRecord(
            id=hid,
            mechanism=mechanism[:200],
            status=status,
            evidence_refs=evidence_refs or [],
            knowledge_ids=knowledge_ids or [],
            note=note[:300],
        )
        self.hypotheses.append(rec)
        return rec

    def update_hypothesis(self, hid: str, *, status: str | None = None, evidence_ref: str | None = None, note: str | None = None) -> HypothesisRecord | None:
        for h in self.hypotheses:
            if h.id != hid:
                continue
            if status and status in HYPOTHESIS_STATUSES:
                h.status = status
            if evidence_ref:
                h.evidence_refs.append(evidence_ref[:120])
            if note:
                h.note = (h.note + " | " + note)[:300] if h.note else note[:300]
            return h
        return None

    def snapshot(self) -> dict[str, Any]:
        return {
            "reviews_cached": list(self.reviews.keys()),
            "tool_counts": {
                "analyze_position": self.analyzes,
                "compare_moves": self.compares,
                "explore_line": self.explores,
                "inspect_relationships": self.relationship_inspects,
                "review_move": len(self.reviews),
                "consult_knowledge": self.knowledge_consults,
                "analyze_threats": self.threat_analyses,
                "analyze_tactics": self.tactical_mechanisms,
                "analyze_strategy": self.strategic_analyses,
            },
            "knowledge_retrieved": list(self.knowledge_retrieved),
            "knowledge_ignored": list(self.knowledge_ignored),
            "hypotheses": [
                {
                    "id": h.id,
                    "mechanism": h.mechanism,
                    "status": h.status,
                    "evidence_refs": h.evidence_refs,
                    "knowledge_ids": h.knowledge_ids,
                    "note": h.note,
                }
                for h in self.hypotheses
            ],
            "reuse_notes": list(self.reuse_notes),
        }


def is_move_review_question(question: str) -> bool:
    return bool(MOVE_REVIEW.search(question or ""))


def relationship_digest(facts: list[dict[str, Any]], *, limit: int = 12) -> list[str]:
    """Human-readable deterministic relationships already present in position facts."""
    out: list[str] = []
    for f in facts:
        if f.get("kind") not in RELATIONSHIP_KINDS:
            continue
        text = describe_fact(f)
        if text:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def sufficiency_checklist(verdict: str | None, explanation_mode: str | None, question: str) -> list[str]:
    """Bounded guidance: what evidence may still be needed after review_move."""
    q = (question or "").lower()
    wants_why = any(w in q for w in ("why", "explain", "reason", "how does", "what makes"))
    wants_compare = any(w in q for w in ("between", "compare", "versus", " vs ", "or ", "difference"))
    mode = explanation_mode or ""
    verdict = verdict or ""
    tips: list[str] = []

    if verdict == "BEST":
        tips.append("Verdict BEST recommends the move under the search policy; it does not by itself explain the mechanism.")
        if wants_why:
            tips.append("Player asked why: inspect_relationships and/or explore_line on 1–2 short defensive replies before answering.")
    elif verdict == "EFFECTIVELY_EQUAL":
        tips.append("Do not invent objective superiority. Investigate practical differences (structure, development, complexity, king safety) with explore_line if useful.")
        if wants_compare:
            tips.append("Name a practical preference only when supported by position facts or verified lines; otherwise say both are fine and describe tradeoffs.")
    elif verdict == "SLIGHTLY_WORSE":
        tips.append("Keep the difference small; identify a concrete practical distinction without escalating to a blunder story.")
    elif verdict == "MEANINGFULLY_WORSE":
        if mode == "CONCRETE":
            tips.append("Use the returned anchor/refutation; explore the mechanism only enough to make the consequence understandable.")
        elif mode == "GRADUAL":
            tips.append("No concrete tactical event was established. You may investigate a plausible mechanism; if none verifies, say so and avoid inventing one.")
        else:
            tips.append("Meaningful gap: gather mechanism evidence before a causal claim.")

    if mode == "NONE" and verdict in ("BEST", "EFFECTIVELY_EQUAL"):
        tips.append("License NONE blocks unsupported causal superiority stories; it does not forbid describing verified board relationships or practical differences.")

    tips.append("Featured opponent replies must be legal and practically relevant (prefer PV/refutation or compare); do not showcase weak speculative counters as proof.")
    tips.append("Stop when the player's question is answered with verified facts — do not repeat review_move/analyze/compare for the same candidates.")
    return tips


def teaching_policy_block() -> str:
    """DEV-motivated teaching guidance (L001–L007). Patterns, not rigid templates."""
    return """Investigation and teaching (Phase 6B)
- Hypotheses: when explaining a move, form a short operational hypothesis (e.g. "exploit hanging Nd4", "add pressure to pinned Nc6", "clear the 8th rank then take Ra8"), optionally motivated by retrieved knowledge cards. Treat it as a proposal — verify with tools before asserting it as fact. Distinguish: observed relationship → proposed mechanism → evidence → supported_in_scope / refuted / unresolved. Relationships or engine preference alone do not support a mechanism.
- Engine-guided path: after review_move/analyze identifies candidates, ask which board relationship or short continuation explains them. Relationship-guided path: start from inspect_relationships / position facts, propose a candidate, then verify with review_move or explore_line. Threat path: use analyze_threats when the question is about danger, defense, or what a move threatens and existing review/relationship evidence is insufficient. Mechanism path: use analyze_tactics when asking why a tactic works, how a pin/fork/trap operates, or why an alternative fails — when current evidence is insufficient. Strategic path: use analyze_strategy for plans, pawn breaks, piece improvement, open files/outposts, exchanges, or quiet positional comparisons when evidence is insufficient — do not auto-invoke merely because review_move returned GRADUAL/NONE. A visible relationship does not prove exploiting it is best; an engine preference does not prove a specific mechanism or plan; a knowledge card does not establish a threat, mechanism, or strategy.
- Evidence sufficiency: having enough evidence to recommend a move is not always enough to explain why, reject an alternative, or teach a mechanism. Continue only when the unanswered part of the question needs it; stop when verified evidence answers the question.
- review_move licenses constrain unsupported claims; they do not forbid further investigation. BEST≠explained; EFFECTIVELY_EQUAL≠"no differences worth discussing"; GRADUAL≠"must invent a positional story"; CONCRETE≠"PV is forced" unless forcedness supports it.
- Opponent resources (L006): if a featured reply is central to your argument, establish legality and practical relevance (explore_line / compare / review evidence). Do not use weak speculative counters as the reason a move is good.
- Teaching shape (adapt to the question; do not force one template): answer directly; name the significant relationship when it matters; explain the mechanism with a short verified line; contrast alternatives when asked; give a local transferable lesson only if it adds value (L005). Prefer relationship-before-move when it clarifies tactics; skip it for ultra-short mate/game-over answers.
- Practical equal moves (L001): when EFFECTIVELY_EQUAL, still discuss meaningful practical differences and may recommend based on complexity/level/preferences — without inventing engine superiority.
- No false universal maxims (L007): state the local reason (e.g. the queen was hanging) — do not generalize to "never capture while your queen is attacked."
- Player language (L002): prefer ordinary chess words; show raw engine units only if the player asked for them or their preferences call for it.
- Negative control: do not mention unrelated pins/hanging pieces just because they appear in the fact list.
"""


def license_policy_block() -> str:
    return """Evidence licenses from review_move (constraints on claims, not a ban on investigation):
- NONE with BEST: do not invent why it is better than an uncompared alternative. You may still explain the move via verified relationships/continuations when the player asks why.
- NONE with EFFECTIVELY_EQUAL: do not claim objective superiority. Investigate and explain practical differences when useful.
- SLIGHT_ONLY: small preference only; no established concrete tactical cause; do not escalate.
- CONCRETE: ground the explanation in the returned anchor, verified/refuting line, and forcedness. Investigate the mechanism if needed for clarity. Do not call a PV forced unless forcedness supports it.
- GRADUAL: meaningful preference without a verified single tactical event. You may investigate a plausible mechanism; if it does not verify, communicate uncertainty — do not invent a forcing tactic or claim material loss without evidence. Absence of a concrete anchor does not prove the reason is "positional."
- Forcedness: UNIQUE_OR_NEAR_UNIQUE → may highlight a strong reply (not automatically "forced"). MULTIPLE_STRONG_REPLIES → several strong replies. UNKNOWN → no forcedness claim.
"""

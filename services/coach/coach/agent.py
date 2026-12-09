"""The coach agent: question -> chess tools -> LLM -> /v1/verify -> grounded answer.

1. Ask the chess API for the position (status, material, facts) and build the context.
2. Route the question to the fast or deep tier.
3. Let the LLM call chess tools and return an answer with structured claims.
4. Convert the claims to the contract's Claim format (SAN -> UCI by the chess API) and send them
   to /v1/verify. Refuted or unverifiable claims go back to the LLM for one revision.
5. If a refuted claim survives, the player gets a safe answer built only from verified data.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

from .board_text import describe_fact, position_brief
from .chess_client import ChessClient
from .config import Settings, TierConfig
from .llm.base import LLMAdapter, LLMResult, LLMUsage
from .game import GameReplay, numbered_game
from .memory import ANONYMOUS, DEFAULT_DEPTH, DEFAULT_LEVEL, PlayerMemory
from .pricing import cost_usd
from .investigation import is_move_review_question, relationship_digest
from .knowledge import retrieve_knowledge
from .knowledge.retrieve import format_retrieval_block
from .endgame_factual import format_material_factual, format_tablebase_factual, format_terminal_factual
from .endgame_intent import EndgameRoute, resolve_domain_routes
from .opening_intent import OpeningRoute
from .prompts import ANSWER_SCHEMA, revision_request, system_prompt
from .schemas import BoardAnnotations, BoardArrow, BoardHighlight, CheckedClaim, CoachLine, CoachRequest, CoachResponse, Usage
from .tools import TOOL_DEFINITIONS, ChessTools
from .verification import ClaimChecker
from .workspace import resolve_navigation_intent, workspace_policy_note
from .working_context import WORKING_CONTEXT, game_key_for

log = logging.getLogger("coach.agent")

# Engine limits per player level (contract decision 7: the caller picks depth and MultiPV).
LEVEL_LIMITS = {
    "beginner": {"depth": 12, "multipv": 2},
    "intermediate": {"depth": 16, "multipv": 3},
    "advanced": {"depth": 20, "multipv": 3},
}

DEEP_WORDS = re.compile(
    r"\b(why|how|plan|plans|strategy|strategic|explain|compare|versus|vs|better|worse|instead|idea|ideas|"
    r"structure|long[- ]term|evaluate|evaluation|what if|review|understand|difference|sacrifice|endgame|"
    r"middlegame|imbalance|weakness|weaknesses|mistakes|habits|repeat|improve)\b",
    re.I,
)
SAN_TOKEN = re.compile(r"\b(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?)[+#]?(?![\w])")
SQUARE = re.compile(r"^[a-h][1-8]$")
# "checkmate in 4-5 moves", "win within 3 moves", "mate in 11 moves" - the count must follow "in"/"within".
MATE_REQUEST = re.compile(
    r"\b(?:check\s?mate|mate|win)\w*\b(?:\s+\w+){0,3}?\s+(?:in|within)\s+(\d{1,2})(?:\s*(?:-|–|—|to|or)\s*(\d{1,2}))?\s*moves?\b",
    re.I,
)
NO_MATE = re.compile(r"\b(?:no|not|don'?t|without|no need (?:for|of)|skip)\b(?:\s+\w+){0,3}?\s+check\s?mate\b", re.I)


@dataclass(frozen=True)
class MateTask:
    """'How can White checkmate in 4-5 moves?': the answer must contain a verified mate in that range."""

    side: str
    lo: int
    hi: int

    def text(self) -> str:
        span = f"{self.lo}-{self.hi}" if self.lo != self.hi else str(self.hi)
        return f"checkmate by {self.side} in {span} {self.side} moves (counting only {self.side}'s moves, the mating move included)"


def mate_task(question: str, side_to_move: str) -> MateTask | None:
    m = MATE_REQUEST.search(question)
    if not m or NO_MATE.search(question):
        return None
    if m.group(2):
        lo, hi = sorted((int(m.group(1)), int(m.group(2))))
    else:  # "in 11 moves" -> its 10th or 11th move
        hi = int(m.group(1))
        lo = max(1, hi - 1)
    if not 1 <= hi <= 20:
        return None
    white, black = re.search(r"\bwhite\b", question, re.I), re.search(r"\bblack\b", question, re.I)
    side = "white" if white and not black else "black" if black and not white else side_to_move
    return MateTask(side, lo, hi)


def mate_problem(task: MateTask, lines: list[CoachLine], fen: str) -> str | None:
    """None if a verified line delivers the requested mate; otherwise what is wrong, for the revision."""
    stm = "white" if fen.split()[1] == "w" else "black"
    seen = "none of the verified lines in your answer ends in checkmate"
    for line in lines:
        moves_by_side = sum(1 for i in range(len(line.steps)) if (i % 2 == 0) == (stm == task.side))
        last = line.steps[-1]
        if last.state == "checkmate" and last.winner == task.side:
            if task.lo <= moves_by_side <= task.hi:
                return None
            seen = f"your line ends in checkmate after {moves_by_side} {task.side} moves, outside the range asked"
    return (
        f"The player asked for {task.text()}, but {seen}. Investigate with explore_line from the correct position. "
        f"If a forced mate in that range is established, give one legal_line ending in the mating move (#) plus a "
        f"checkmate claim (color={task.side}, after=the whole line). If only a conditional mating line exists, "
        f"say it is not forced, mark cooperative defender mistakes with ??, and do not claim forced mate. "
        f"If neither can be established, say so rather than inventing a cooperative mate."
    )


def route(req: CoachRequest) -> str:
    """'deep' for questions that need real reasoning, 'fast' for quick lookups."""
    if req.depth != "auto":
        return req.depth
    q = req.question
    if len(q) > 180 or DEEP_WORDS.search(q) or len(SAN_TOKEN.findall(q)) >= 2:
        return "deep"
    return "fast"


class CoachAgent:
    def __init__(
        self,
        settings: Settings,
        chess: ChessClient,
        llm: LLMAdapter,
        memory: PlayerMemory | None = None,
        explanation_store: Any | None = None,
    ):
        self.settings = settings
        self.chess = chess
        self.llm = llm
        self.memory = memory
        self.explanation_store = explanation_store
        self.replay = GameReplay(chess)
        self._engine_real: bool | None = None

    async def _engine_is_real(self) -> bool:
        """Whether the chess API runs a real engine (the mock reports engine name "mock")."""
        if self._engine_real is None:
            try:
                self._engine_real = ((await self.chess.health()).get("engine") or {}).get("name") != "mock"
            except Exception:
                return False
        return self._engine_real

    async def ask(self, req: CoachRequest) -> CoachResponse:
        started = time.monotonic()
        position = req.position.model_dump()
        pos = await self.chess.position(position)  # also validates the position (422 on bad FEN/history)
        fen = pos["position"]["fen"]

        side_to_move = "white" if fen.split()[1] == "w" else "black"
        task = mate_task(req.question, side_to_move)
        ply_count = len(req.position.moves)
        status = pos.get("status") or {}
        gkey = game_key_for(position, req.workspace)
        work = WORKING_CONTEXT.get(req.player_id, req.session_id, gkey)
        opening_route, endgame_route, active_domain = (
            resolve_domain_routes(
                req.question,
                fen=fen,
                ply_count=ply_count,
                game_over=bool(status.get("is_game_over")),
                status_state=status.get("state"),
                opening_enabled=self.settings.opening_context_enabled and not task,
                endgame_enabled=self.settings.endgame_context_enabled and not task,
                inherited_opening_query=work.opening_query,
                inherited_branch_ply=work.branch_ply,
            )
            if not task
            else (
                OpeningRoute("none", None, reasons=("mate_task",)),
                EndgameRoute("none", None, reasons=("mate_task",)),
                "neither",
            )
        )
        tier = "deep" if task and req.depth != "fast" else route(req)
        if opening_route.path == "direct_lookup" or endgame_route.path == "factual_direct":
            tier = "fast" if req.depth == "auto" else tier
        elif (
            opening_route.path in {"conceptual_synthesis", "active_investigation"}
            or endgame_route.path in {"conceptual_technique", "tablebase_supported", "engine_assisted"}
        ) and req.depth == "auto":
            tier = "deep"
        tier_cfg: TierConfig = self.settings.deep if tier == "deep" else self.settings.fast
        remember = self.memory is not None and req.player_id != ANONYMOUS
        profile = self.memory.profile(req.player_id) if remember else None
        level = profile["level"] if profile else DEFAULT_LEVEL
        depth = profile["explanation_depth"] if profile else DEFAULT_DEPTH
        limits = {"depth": LEVEL_LIMITS[level]["depth"]}
        game_sans = await self.replay.sans(position)

        opening_payload: dict[str, Any] | None = None
        if opening_route.path != "none":
            opening_payload = await self._fetch_opening_context(req, position, opening_route)
            # Opening Path A: complete deterministic answer when available (zero LLM).
            if (
                opening_route.path == "direct_lookup"
                and opening_payload
                and opening_payload.get("direct_answer")
                and not (opening_payload.get("name_resolution") or {}).get("ambiguous")
            ):
                response = CoachResponse(
                    answer=opening_payload["direct_answer"].strip(),
                    annotations=BoardAnnotations(),
                    claims=[],
                    tools_used=["position", "opening-context"],
                    model="deterministic-opening",
                    tier="fast",
                )
                response.level, response.explanation_depth = level, depth
                response.tools_called = ["opening_context"]
                response.usage = Usage(
                    input_tokens=0,
                    cached_tokens=0,
                    output_tokens=0,
                    reasoning_tokens=0,
                    llm_calls=0,
                    cost_usd=0.0,
                )
                log.info(
                    "answer tier=fast model=deterministic-opening calls=0 opening_path=direct_lookup %.1fs",
                    time.monotonic() - started,
                )
                return self._with_workspace_actions(req, response)

        endgame_payload: dict[str, Any] | None = None
        tablebase_payload: dict[str, Any] | None = None
        if endgame_route.path != "none":
            # Endgame Path A: factual complete answers with zero LLM when evidence resolves the question.
            if endgame_route.path == "factual_direct" and endgame_route.factual_complete:
                factual = format_terminal_factual(pos)
                tools_used = ["position"]
                tools_called: list[str] = []
                if factual is None and endgame_route.projection == "material_factual":
                    factual = format_material_factual(pos)
                if factual is None and endgame_route.include_tablebase:
                    tablebase_payload = await self._fetch_tablebase(position, include_moves=False)
                    if tablebase_payload:
                        tools_used.append("tablebase-probe")
                        tools_called.append("tablebase_probe")
                        factual = format_tablebase_factual(tablebase_payload)
                if factual:
                    response = CoachResponse(
                        answer=factual.strip(),
                        annotations=BoardAnnotations(),
                        claims=[],
                        tools_used=tools_used,
                        model="deterministic-endgame",
                        tier="fast",
                    )
                    response.level, response.explanation_depth = level, depth
                    response.tools_called = tools_called or ["position"]
                    response.usage = Usage(
                        input_tokens=0,
                        cached_tokens=0,
                        output_tokens=0,
                        reasoning_tokens=0,
                        llm_calls=0,
                        cost_usd=0.0,
                    )
                    log.info(
                        "answer tier=fast model=deterministic-endgame calls=0 endgame_path=factual_direct domain=%s %.1fs",
                        active_domain,
                        time.monotonic() - started,
                    )
                    return self._with_workspace_actions(req, response)
                # Incomplete factual — fall through to prefetch + synthesis / investigation.

            endgame_payload = await self._fetch_endgame_context(req, position, endgame_route)
            if endgame_route.include_tablebase and tablebase_payload is None:
                # Prefer reuse from endgame package; optional dedicated probe only when needed for moves.
                if endgame_route.include_candidates or endgame_route.projection in {
                    "outcome_inquiry",
                    "candidate_comparison",
                }:
                    tablebase_payload = await self._fetch_tablebase(
                        position,
                        include_moves=endgame_route.include_candidates,
                    )

        opening_skill_budget = (
            opening_route.max_skill_calls if opening_route.path != "none" else 0
        )
        if opening_route.path == "active_investigation" and opening_skill_budget <= 0:
            opening_skill_budget = self.settings.opening_max_skill_calls
        endgame_skill_budget = (
            endgame_route.max_skill_calls if endgame_route.path != "none" else 0
        )
        if endgame_route.path == "engine_assisted" and endgame_skill_budget <= 0:
            endgame_skill_budget = self.settings.endgame_max_skill_calls

        # Seed working-context branch from catalog identity before tool loop (Phase 8E).
        if opening_payload and work.branch_ply is None:
            identity = ((opening_payload.get("prompt_context") or {}).get("identity") or {})
            last = identity.get("last_historical") or {}
            if isinstance(last, dict) and last.get("name"):
                work.opening_query = work.opening_query or last["name"]
                work.topic = "opening"
            entry_id = last.get("entry_id") if isinstance(last, dict) else None
            if entry_id:
                try:
                    from .opening_catalog import catalog_entry_ply

                    depth = catalog_entry_ply(entry_id)
                    if depth is not None and depth <= ply_count:
                        qlow = req.question.lower()
                        if any(w in qlow for w in ("accept", "took the", "takes the", "exf4", "another trap", "another variation")):
                            work.branch_ply = min(ply_count, depth + 1)
                            work.branch_description = f"after acceptance (~ply {work.branch_ply})"
                        elif opening_route.prefer_branch_ply is None and "trap" in qlow:
                            work.branch_ply = min(ply_count, depth + 1)
                            work.branch_description = last.get("name") or f"opening branch ply {work.branch_ply}"
                except Exception:  # noqa: BLE001
                    pass

        branch_ply = opening_route.prefer_branch_ply if opening_route.prefer_branch_ply is not None else work.branch_ply
        tools = ChessTools(
            self.chess, position, fen, limits,
            engine_real=await self._engine_is_real(), player_color=req.player_color, game_sans=game_sans,
            question=req.question,
            knowledge_enabled=self.settings.knowledge_enabled,
            knowledge_limit=self.settings.knowledge_limit,
            initial_facts=pos.get("facts") or [],
            opening_enabled=self.settings.opening_context_enabled,
            opening_max_skill_calls=opening_skill_budget,
            opening_path=opening_route.path if opening_route.path != "none" else None,
            endgame_enabled=self.settings.endgame_context_enabled,
            endgame_max_skill_calls=endgame_skill_budget,
            endgame_max_tb_probes=self.settings.endgame_max_tb_probes,
            endgame_path=endgame_route.path if endgame_route.path != "none" else None,
            endgame_tablebase_review=self.settings.endgame_tablebase_review,
            prefer_branch_ply=branch_ply,
        )
        # Prefetch historical branch when opening follow-up / trap asks point at an earlier ply.
        if branch_ply is not None and branch_ply < ply_count:
            try:
                await tools._tool_register_game_position(
                    ply=int(branch_ply),
                    description=work.branch_description or f"branch ply {branch_ply}",
                    set_active=True,
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("prefer_branch_ply register failed: %s", exc)
        tools.used.append("position")
        if opening_payload:
            tools.used.append("opening-context")
            tools.investigation.opening_fetches = 1
        if endgame_payload:
            tools.used.append("endgame-context")
            tools.investigation.endgame_fetches = 1
            pkg = endgame_payload.get("package") or {}
            used = int(((pkg.get("probe_budget") or {}).get("used")) or 0)
            if used:
                tools.investigation.endgame_tb_probes += used
        if tablebase_payload:
            if "tablebase-probe" not in tools.used:
                tools.used.append("tablebase-probe")
            tools.investigation.record_tb_probe(fen, "prefetch_tablebase")
            tools.investigation.tablebase_cache[fen + "|False||False"] = {
                "probe_status": tablebase_payload.get("probe_status"),
                "raw_outcome": tablebase_payload.get("raw_outcome"),
                "normalized_outcome": tablebase_payload.get("normalized_outcome"),
                "clock": tablebase_payload.get("clock"),
                "moves": tablebase_payload.get("moves") or [],
                "completeness": tablebase_payload.get("completeness"),
                "failure": tablebase_payload.get("failure"),
                "limitations": tablebase_payload.get("limitations"),
                "game_status": tablebase_payload.get("game_status"),
            }

        messages = [
            {
                "role": "user" if t.role == "user" else "assistant",
                # Turns about another position (or another game) must not be read as about this one.
                "content": f"[This message was about a different position: {t.fen}]\n{t.content}" if t.fen and t.fen != fen else t.content,
            }
            for t in req.history[-6:]
        ]
        memory_note = self.memory.context(profile, req.session_id) if profile else None
        knowledge_hits = retrieve_knowledge(
            facts=pos.get("facts") or [],
            question=req.question,
            limit=self.settings.knowledge_limit,
            enabled=self.settings.knowledge_enabled,
        )
        tools.investigation.knowledge_retrieved = [h.record.id for h in knowledge_hits]
        context = self._context(
            pos,
            req,
            memory_note,
            game_sans,
            knowledge_hits=knowledge_hits,
            opening_payload=opening_payload,
            opening_route=opening_route,
            endgame_payload=endgame_payload,
            endgame_route=endgame_route,
            tablebase_payload=tablebase_payload,
            active_domain=active_domain,
            working_block=work.prompt_block(),
            scope_hint=(
                f"Registered investigation roots available via list_investigation_positions; "
                f"active={tools.registry.active_id}. Displayed FEN remains {fen}."
            ),
        )
        if task:
            context += f"\n\nTask: give a line that ends in {task.text()}."
        if req.explanation_id and self.explanation_store is not None:
            ex_job = self.explanation_store.get(req.explanation_id)
            if ex_job and ex_job.get("artifact"):
                context += "\n\n" + self._explanation_followup_block(ex_job["artifact"])
        if req.review_session_id or req.review_stage == "interactive":
            context += "\n\n" + self._review_session_block(req)
        context += f"\n\n{workspace_policy_note()}"
        messages.append({"role": "user", "content": context})
        tool_defs = TOOL_DEFINITIONS
        disabled = set()
        if not self.settings.threat_analysis_enabled:
            disabled.add("analyze_threats")
        if not self.settings.tactical_mechanism_enabled:
            disabled.add("analyze_tactics")
        if not self.settings.strategic_reasoning_enabled:
            disabled.add("analyze_strategy")
        if not self.settings.opening_context_enabled:
            disabled.add("opening_context")
        if not self.settings.endgame_context_enabled:
            disabled.update(
                {"endgame_context", "tablebase_probe", "request_endgame_escalation", "analyze_endgame"}
            )
        # Path A: strip engine-heavy tools. Path B: strip unless escalated (budget > 0).
        engine_heavy = {
            "analyze_position",
            "compare_moves",
            "review_move",
            "review_last_move",
            "analyze_threats",
            "analyze_tactics",
            "analyze_strategy",
            "analyze_endgame",
        }
        if opening_route.path == "direct_lookup":
            disabled.update(engine_heavy | {"review_game"})
        elif opening_route.path == "conceptual_synthesis" and not opening_route.allow_engine_tools:
            disabled.update(engine_heavy)
        if endgame_route.path == "factual_direct":
            disabled.update(engine_heavy | {"review_game"})
        elif endgame_route.path == "conceptual_technique" and not endgame_route.allow_engine_tools:
            disabled.update(engine_heavy)
        elif endgame_route.path == "tablebase_supported" and not endgame_route.allow_engine_tools:
            # TB path: keep tablebase tools; strip engine unless escalated later via tool.
            disabled.update(engine_heavy)
        if disabled:
            tool_defs = [t for t in TOOL_DEFINITIONS if t["name"] not in disabled]
        max_rounds = self.settings.max_tool_rounds
        if opening_route.path == "conceptual_synthesis":
            max_rounds = min(max_rounds, self.settings.opening_max_tool_rounds)
            if opening_route.allow_engine_tools:
                max_rounds = min(self.settings.max_tool_rounds, max(max_rounds, 3))
        elif opening_route.path == "direct_lookup":
            max_rounds = min(max_rounds, 2)
        if endgame_route.path == "conceptual_technique":
            max_rounds = min(max_rounds, self.settings.endgame_max_tool_rounds)
        elif endgame_route.path == "factual_direct":
            max_rounds = min(max_rounds, 2)
        elif endgame_route.path == "tablebase_supported":
            max_rounds = min(max_rounds, self.settings.endgame_max_tool_rounds)
        elif endgame_route.path == "engine_assisted":
            max_rounds = min(self.settings.max_tool_rounds, max(max_rounds, 3))
        common = dict(
            model=tier_cfg.model,
            effort=tier_cfg.effort,
            system=system_prompt(level, depth),
            tools=tool_defs,
            execute=tools.run,
            output_schema=ANSWER_SCHEMA,
            max_tool_rounds=max_rounds,
        )

        usage = LLMUsage()
        result: LLMResult = await self.llm.run(messages=messages, **common)
        usage.add(result.usage)
        checked, steps, line_roots = await self._verify(result.output.get("claims", []), position, limits, tools)

        # A checkmate-in-N request gets one extra round to find the mate.
        for _ in range(self.settings.max_revisions + (1 if task else 0)):
            problems = [
                f"\"{c.text}\" (checked: {c.checked}): {c.result['verdict']} - {c.result['reason']}"
                for c in checked
                if c.result["verdict"] != "supported"
            ]
            # Phase 8E.1: unsupported claim text must not remain in the visible answer after claims are dropped.
            answer_draft = (result.output.get("answer") or "").strip()
            for c in checked:
                if c.result.get("verdict") == "supported":
                    continue
                frag = (c.text or "").strip()
                if len(frag) >= 12 and frag in answer_draft:
                    problems.append(
                        f"visible answer still contains unsupported assertion {frag!r} "
                        f"({c.result.get('verdict')}); remove or correct it in the prose as well as claims"
                    )
            if task:
                missing = mate_problem(task, self._lines(checked, steps, fen, line_roots), fen)
                if missing:
                    problems.append(missing)
            if not problems:
                break
            result = await self.llm.run(messages=[{"role": "user", "content": revision_request(problems)}], state=result.state, **common)
            usage.add(result.usage)
            checked, steps, line_roots = await self._verify(result.output.get("claims", []), position, limits, tools)

        refuted = [c for c in checked if c.result["verdict"] == "refuted"]
        model_name = result.model
        answer_final = (result.output.get("answer") or "").strip()
        # Conservative fallback if prose still embeds a refuted claim fragment after revisions.
        prose_leak = any(
            (c.text or "").strip() and len((c.text or "").strip()) >= 12 and (c.text or "").strip() in answer_final
            for c in refuted
        )
        if refuted or prose_leak:
            log.warning(
                "falling back: refuted=%d prose_leak=%s claims=%s",
                len(refuted),
                prose_leak,
                [c.text for c in refuted],
            )
            response = self._fallback(pos, tools, model_name)
        else:
            response = CoachResponse(
                answer=answer_final,
                annotations=await self._annotations(result.output, position),
                claims=checked,
                tools_used=tools.used,
                model=model_name,
                tier=tier,
                lines=self._lines(checked, steps, fen, line_roots),
            )
        response.level, response.explanation_depth = level, depth
        response.tools_called = list(tools.called)
        response.usage = Usage(
            input_tokens=usage.input_tokens,
            cached_tokens=usage.cached_tokens,
            output_tokens=usage.output_tokens,
            reasoning_tokens=usage.reasoning_tokens,
            llm_calls=usage.calls,
            cost_usd=cost_usd(tier_cfg.model, usage),
        )
        if remember:
            self.memory.record_interaction(
                req.player_id, req.session_id or "default", req.question, response.answer, fen, response.tier, response.usage.cost_usd
            )
            for m in tools.mistakes:
                self.memory.record_mistakes(req.player_id, m["fen"], m["move"], m["color"], m["patterns"])
        # Update conversational working context (bounded; not Player Model).
        if opening_route.path != "none" and (opening_route.opening_query or work.opening_query):
            work.opening_query = opening_route.opening_query or work.opening_query
            work.topic = work.topic or "opening"
        if opening_payload:
            identity = ((opening_payload.get("prompt_context") or {}).get("identity") or {})
            last = identity.get("last_historical") or {}
            if isinstance(last, dict) and last.get("name"):
                work.opening_query = work.opening_query or last["name"]
                work.topic = "opening"
            # Catalog defining length → suggested earlier branch (not Vienna-specific).
            entry_id = last.get("entry_id") if isinstance(last, dict) else None
            if entry_id and work.branch_ply is None:
                try:
                    from .opening_catalog import catalog_entry_ply

                    depth = catalog_entry_ply(entry_id)
                    if depth is not None and depth <= ply_count:
                        # If the user talks about accepting a gambit pawn, prefer one ply past defining moves.
                        qlow = req.question.lower()
                        if any(w in qlow for w in ("accept", "took the", "takes the", "exf4", "axb", "dxc")):
                            work.branch_ply = min(ply_count, depth + 1)
                            work.branch_description = work.branch_description or f"after acceptance (~ply {work.branch_ply})"
                        else:
                            work.branch_ply = depth
                            work.branch_description = work.branch_description or last.get("name")
                except Exception:  # noqa: BLE001
                    pass
        if opening_route.prefer_branch_ply is not None:
            work.branch_ply = opening_route.prefer_branch_ply
        # Heuristic: if tools registered a historical ply, remember it as branch.
        for note in tools.investigation.position_notes:
            if note.startswith("register_game_position:hist_ply_"):
                try:
                    work.branch_ply = int(note.rsplit("_", 1)[-1])
                except ValueError:
                    pass
        if response.answer:
            work.last_variation_summary = response.answer[:240]
        work.investigated_ids = [p["id"] for p in tools.registry.list()][-8:]
        if response.lines:
            work.register_lines(response.lines, game_key=gkey, session_id=req.session_id, provenance="hypothetical")
        WORKING_CONTEXT.save(req.player_id, req.session_id, gkey, work)
        response = self._with_workspace_actions(req, response, work=work, gkey=gkey)
        verdicts = [c.result["verdict"] for c in response.claims]
        log.info(
            "answer tier=%s model=%s calls=%d in=%d cached=%d out=%d reasoning=%d cost=$%.4f claims=%s tools=%s workspace=%s %.1fs",
            response.tier, response.model, usage.calls, usage.input_tokens, usage.cached_tokens, usage.output_tokens,
            usage.reasoning_tokens, response.usage.cost_usd, verdicts, tools.used,
            [a.type for a in response.workspace_actions], time.monotonic() - started,
        )
        return response

    async def _fetch_opening_context(
        self, req: CoachRequest, position: dict[str, Any], opening_route: OpeningRoute
    ) -> dict[str, Any] | None:
        body: dict[str, Any] = {
            "position": position,
            "question": req.question,
            "projection": opening_route.projection or "general_opening_explanation",
            "execution_path": opening_route.path,
            "include_trajectories": opening_route.path != "direct_lookup",
            "opening_query": opening_route.opening_query,
            "contrast_with": opening_route.contrast_with,
        }
        try:
            return await self.chess.opening_context(body)
        except Exception as exc:  # noqa: BLE001
            log.warning("opening_context fetch failed: %s", exc)
            return None

    async def _fetch_endgame_context(
        self, req: CoachRequest, position: dict[str, Any], endgame_route: EndgameRoute
    ) -> dict[str, Any] | None:
        technique_ids = None
        if endgame_route.technique_query:
            # Map common names to library ids
            raw = endgame_route.technique_query.lower().replace(" ", "_")
            aliases = {
                "king_and_rook_mate": "kr_mate",
                "rook_mate": "kr_mate",
                "king_and_queen_mate": "kq_mate",
                "queen_mate": "kq_mate",
                "key_square": "key_squares",
                "key_squares": "key_squares",
                "square_rule": "square_rule",
                "rule_of_the_square": "square_rule",
                "wrong_bishop": "wrong_bishop_rook_pawn",
                "wrong_colored_bishop": "wrong_bishop_rook_pawn",
                "wrong_coloured_bishop": "wrong_bishop_rook_pawn",
            }
            tid = aliases.get(raw, raw)
            technique_ids = [tid]
        body: dict[str, Any] = {
            "position": position,
            "question": req.question,
            "projection": endgame_route.projection or "position_technique",
            "technique_ids": technique_ids,
            "position_id": endgame_route.position_id,
            "include_tablebase": bool(endgame_route.include_tablebase),
            "include_candidates": bool(endgame_route.include_candidates),
            "include_trajectories": endgame_route.path != "factual_direct",
            "max_probes": self.settings.endgame_max_tb_probes,
        }
        try:
            return await self.chess.endgame_context(body)
        except Exception as exc:  # noqa: BLE001
            log.warning("endgame_context fetch failed: %s", exc)
            return None

    async def _fetch_tablebase(
        self,
        position: dict[str, Any],
        *,
        include_moves: bool = False,
        moves: list[str] | None = None,
    ) -> dict[str, Any] | None:
        body: dict[str, Any] = {
            "position": position,
            "include_moves": include_moves,
            "max_probes": self.settings.endgame_max_tb_probes,
        }
        if moves:
            body["moves"] = moves
            body["compare_only"] = True
        try:
            return await self.chess.tablebase_probe(body)
        except Exception as exc:  # noqa: BLE001
            log.warning("tablebase_probe fetch failed: %s", exc)
            return None

    # ---------------------------------------------------------------- context

    @staticmethod
    def _context(
        pos: dict[str, Any],
        req: CoachRequest,
        memory_note: str | None = None,
        game_sans: list[str] | None = None,
        knowledge_hits: list | None = None,
        opening_payload: dict[str, Any] | None = None,
        opening_route: OpeningRoute | None = None,
        endgame_payload: dict[str, Any] | None = None,
        endgame_route: EndgameRoute | None = None,
        tablebase_payload: dict[str, Any] | None = None,
        active_domain: str = "neither",
        working_block: str = "",
        scope_hint: str = "",
    ) -> str:
        last = req.last_move.san if req.last_move else None
        game = numbered_game(game_sans, req.position.start_fen) if game_sans else "none yet"
        side = (
            f"The board faces {req.player_color}, so the player probably plays {req.player_color}. If the question says they "
            "play the other side, believe the question (and pass that side to review_game). Judge the player's moves, not "
            "the opponent's.\n"
            if req.player_color
            else ""
        )
        relationships = relationship_digest(pos.get("facts") or [], limit=8)
        rel_block = ""
        if relationships:
            rel_block = (
                "\nNotable board relationships already known to the rules engine "
                "(facts, not proof they should be exploited):\n"
                + "\n".join(f"- {r}" for r in relationships)
                + "\n"
            )
        review_hint = ""
        eg_none = not endgame_route or endgame_route.path == "none"
        op_none = not opening_route or opening_route.path == "none"
        if is_move_review_question(req.question) and op_none and eg_none:
            review_hint = (
                "\nOrchestration hint: this looks like a move-review question — prefer review_move "
                "(once per candidate), then inspect_relationships / explore_line if you still need a mechanism.\n"
            )
        opening_block = ""
        if opening_payload and opening_route and opening_route.path != "none":
            opening_block = "\n" + (opening_payload.get("prompt_text") or "") + "\n"
            meta = opening_payload.get("meta") or {}
            if opening_route.path == "conceptual_synthesis":
                if opening_route.allow_engine_tools:
                    opening_block += (
                        "\nOrchestration hint: Opening Mode Path B with bounded escalation. "
                        f"Reuse opening evidence for ideas/structures; at most {opening_route.max_skill_calls} "
                        "engine skill call(s) only for concrete soundness/tactics that concepts cannot settle. "
                        "Do not run multi-skill orchestration for ordinary teaching.\n"
                    )
                else:
                    opening_block += (
                        "\nOrchestration hint: Opening Mode Path B (conceptual synthesis). "
                        "Answer from opening evidence + board summary. Do not call Stockfish skills. "
                        "Explain distinctive ideas and trade-offs; separate current facts from future typical plans.\n"
                    )
            elif opening_route.path == "active_investigation":
                opening_block += (
                    "\nOrchestration hint: Opening Mode Path C (active investigation). "
                    f"At most {opening_route.max_skill_calls} engine skill call(s). "
                    "Investigate the concrete tactical/soundness question; reuse opening evidence for framing.\n"
                )
            if meta.get("needs_live_investigation") and not opening_route.allow_engine_tools:
                opening_block += (
                    "Note: some concepts flag needs_live_investigation — acknowledge uncertainty rather than "
                    "asserting soundness without tools.\n"
                )
            pc_bytes = meta.get("prompt_context_bytes") or meta.get("serialized_prompt_bytes")
            if pc_bytes:
                opening_block += f"(Opening prompt context ~{pc_bytes} bytes; catalog/concepts only.)\n"

        endgame_block = ""
        if endgame_payload and endgame_route and endgame_route.path != "none":
            endgame_block = "\nEndgame evidence (deterministic recognition/technique package):\n"
            endgame_block += (endgame_payload.get("prompt_text") or "") + "\n"
            meta = endgame_payload.get("meta") or {}
            prompt_ctx = endgame_payload.get("prompt_context") or {}
            if endgame_route.path == "conceptual_technique":
                endgame_block += (
                    "\nOrchestration hint: Endgame Path B (conceptual technique). "
                    "Teach the technique with objectives/milestones/defense from this evidence. "
                    "Distinguish general theory from the actual displayed board. "
                    "Do not call Stockfish or tablebases by default. "
                    "If a concrete unanswered tactic blocks teaching, call request_endgame_escalation with a concrete reason.\n"
                )
            elif endgame_route.path == "tablebase_supported":
                endgame_block += (
                    "\nOrchestration hint: Endgame Path C (tablebase-supported). "
                    "Use exact outcome evidence when available; prefer cached probes. "
                    "Explain technique progress separately from outcome preservation. "
                    "Do not rank moves solely by DTZ/DTM. Escalate to engine skills only if TB fails or tactics remain unresolved.\n"
                )
            elif endgame_route.path == "engine_assisted":
                endgame_block += (
                    "\nOrchestration hint: Endgame Path D (engine-assisted). "
                    f"At most {endgame_route.max_skill_calls} engine skill call(s). "
                    "Prefer review_move for move questions; attach tablebase overlay when present. "
                    "Call analyze_endgame only for complex conversion, competing plans, defensive "
                    "mechanisms, fortress hypotheses, or transitions — not for every endgame. "
                    "Keep theoretical outcome, engine quality, milestone evidence, and teaching preference separate.\n"
                )
            elif endgame_route.path == "factual_direct":
                endgame_block += (
                    "\nOrchestration hint: Endgame Path A (factual). Answer from exact evidence; "
                    "do not invent WDL when unavailable.\n"
                )
            if prompt_ctx.get("requested_theoretical_reference"):
                endgame_block += (
                    "Requested teaching reference is separate from the player's actual board — "
                    "do not evaluate the player's move on the illustrative position.\n"
                )
            unc = prompt_ctx.get("uncertainty") or []
            if unc:
                endgame_block += "Uncertainty: " + "; ".join(unc[:3]) + "\n"
            pc_bytes = meta.get("serialized_prompt_bytes")
            if pc_bytes:
                endgame_block += f"(Endgame prompt context ~{pc_bytes} bytes.)\n"

        tb_block = ""
        if tablebase_payload:
            raw = tablebase_payload.get("raw_outcome") or {}
            norm = tablebase_payload.get("normalized_outcome") or {}
            clock = tablebase_payload.get("clock") or {}
            tb_block = (
                "\nTablebase evidence (optional exact):\n"
                f"- probe_status: {tablebase_payload.get('probe_status')}\n"
                f"- provider: {tablebase_payload.get('provider')}\n"
                f"- WDL (side to move): {raw.get('wdl')}\n"
                f"- normalized: {norm.get('outcome_class')} license={norm.get('claim_license')}\n"
                f"- clock interpretation: {clock.get('actual_clock_interpretation')}\n"
                f"- completeness: {tablebase_payload.get('completeness')}\n"
                "Do not treat this as mate distance; do not claim actual-game wins from raw WDL alone "
                "when clock interpretation is unresolved.\n"
            )

        knowledge_block = format_retrieval_block(knowledge_hits or [])
        if knowledge_block:
            knowledge_block = "\n" + knowledge_block + "\n"
        domain_note = f"\nActive coaching domain for this question: {active_domain}.\n" if active_domain != "neither" else ""
        scope = ""
        if working_block:
            scope += working_block + "\n\n"
        if scope_hint:
            scope += scope_hint + "\n\n"
        return (
            (f"{memory_note}\n\n" if memory_note else "")
            + side
            + scope
            + f"Game so far ({len(req.position.moves)} plies, from the rules engine): {game}\n\n"
            "Displayed board (ground truth from the rules engine; default investigation root unless you register another):\n"
            f"{position_brief(pos, last)}\n"
            f"{rel_block}"
            f"{domain_note}"
            f"{opening_block}"
            f"{endgame_block}"
            f"{tb_block}"
            f"{knowledge_block}"
            f"{review_hint}\n"
            f"Question: {req.question.strip()}"
        )

    # ---------------------------------------------------------------- verification

    async def _verify(
        self, raw_claims: list[dict[str, Any]], position: dict[str, Any], limits: dict[str, Any], tools: ChessTools
    ) -> tuple[list[CheckedClaim], dict[str, list[dict[str, Any]]], dict[str, str]]:
        if raw_claims and "verify" not in tools.used:
            tools.used.append("verify")
        checker = ClaimChecker(
            self.chess,
            position,
            limits,
            resolve_root=tools.resolve_position_ref,
            default_start_fen=position.get("start_fen"),
        )
        checked = await checker.check(raw_claims)
        return checked, checker.lines, checker.line_start_fen

    @staticmethod
    def _lines(
        checked: list[CheckedClaim],
        steps: dict[str, list[dict[str, Any]]],
        start_fen: str,
        line_start_fen: dict[str, str] | None = None,
    ) -> list[CoachLine]:
        """Supported line and move claims as playable lines (longest first, no duplicates or prefixes, at most 3)."""
        out: dict[tuple[str, ...], CoachLine] = {}
        for c in checked:
            cid = c.result.get("id", "")
            line = steps.get(cid)
            if not line or c.result.get("verdict") != "supported":
                continue
            key = tuple(s["uci"] for s in line)
            root_fen = (line_start_fen or {}).get(cid) or start_fen
            if key not in out:
                out[key] = CoachLine(title=c.text, start_fen=root_fen, steps=line)
        # A move that is just the start of a longer line adds nothing to play back.
        keys = list(out)
        kept = [out[k] for k in keys if not any(len(o) > len(k) and o[: len(k)] == k for o in keys)]
        return sorted(kept, key=lambda l: -len(l.steps))[:3]

    # ---------------------------------------------------------------- annotations

    async def _annotations(self, output: dict[str, Any], position: dict[str, Any]) -> BoardAnnotations:
        arrows: list[BoardArrow] = []
        for a in output.get("arrows", [])[:4]:
            frm, to = a.get("from"), a.get("to")
            if a.get("move"):  # squares come from the chess API, not from the model
                u, _ = await self.chess.to_uci(position, a["move"])
                if not u:
                    continue
                frm, to = u[:2], u[2:4]
            if frm and to and SQUARE.match(frm) and SQUARE.match(to) and frm != to:
                arrows.append(BoardArrow(**{"from": frm, "to": to, "color": a.get("color", "blue")}))
        highlights = [
            BoardHighlight(square=h["square"], color=h.get("color", "yellow"))
            for h in output.get("highlights", [])[:4]
            if SQUARE.match(h.get("square") or "")
        ]
        return BoardAnnotations(arrows=arrows, highlights=highlights)

    def _review_session_block(self, req: CoachRequest) -> str:
        """Compact Game Review session cues for the shared conversational agent."""
        lines = [
            "Active Game Review session (interactive study of an imported game):",
            f"- review_session_id={req.review_session_id or '(none)'}",
            f"- review_perspective={req.review_perspective or '(unspecified)'}",
            f"- review_stage={req.review_stage or 'interactive'}",
            "- Prefer historical game-tree roots via register_game_position when the user asks about a past move.",
            "- Do not silently rewrite deterministic Game Review classifications or accuracy stats.",
            "- Distinguish the actual mainline from hypothetical / engine variations.",
        ]
        return "\n".join(lines)

    def _explanation_followup_block(self, artifact: dict[str, Any]) -> str:
        """Compact Game Explanations context for conversational follow-ups."""
        moments = artifact.get("selected_moments") or []
        lines = [
            "Active Game Explanations artifact (follow-up context):",
            f"- explanation_id={artifact.get('explanation_id')} status={artifact.get('status')}",
            f"- perspective={artifact.get('perspective')}",
            f"- narrative={(artifact.get('narrative') or {}).get('summary') or '(none)'}",
            "- Selected moments (labels are signals only):",
        ]
        for m in moments[:8]:
            lines.append(
                f"  • {m.get('moment_id')} ply={m.get('ply')} {m.get('san')} "
                f"label={m.get('classification_label')} q={m.get('investigation_question')}"
            )
        lessons = artifact.get("lessons") or []
        if lessons:
            lines.append("- Lessons:")
            for L in lessons[:5]:
                lines.append(f"  • {L.get('title')}: {L.get('what_to_notice')}")
        lines.append(
            "Use register_game_position for the relevant ply before analyzing. "
            "Do not silently alter stored Game Review classifications."
        )
        return "\n".join(lines)

    # ---------------------------------------------------------------- workspace (Phase 9)

    def _with_workspace_actions(
        self,
        req: CoachRequest,
        response: CoachResponse,
        *,
        work: Any | None = None,
        gkey: str | None = None,
    ) -> CoachResponse:
        """Attach deterministic board-navigation actions for explicit player requests."""
        from .schemas import WorkspaceContext
        from .working_context import PlayableVariation, WORKING_CONTEXT, game_key_for

        ws = req.workspace or WorkspaceContext()
        key = gkey if gkey is not None else game_key_for(req.position.model_dump() if hasattr(req.position, "model_dump") else {"start_fen": getattr(req.position, "start_fen", ""), "moves": getattr(req.position, "moves", [])})
        ctx = work or WORKING_CONTEXT.get(req.player_id, req.session_id, key)
        answer_vars = [
            PlayableVariation.from_line(ln, game_key=key, session_id=req.session_id, ordinal=i)
            for i, ln in enumerate(response.lines or [], start=1)
            if ln.steps
        ]
        # Ensure current-answer lines are visible to the resolver even on early return paths.
        if answer_vars and work is None:
            ctx.register_lines(response.lines, game_key=key, session_id=req.session_id)

        actions, clarify = resolve_navigation_intent(
            req.question,
            workspace=ws,
            answer_variations=answer_vars,
            known_variations=list(ctx.playable_variations),
            last_shown_variation_id=ctx.last_shown_variation_id,
        )
        response.workspace_actions = actions
        if clarify:
            note = f"\n\n{clarify}"
            if note.strip() not in (response.answer or ""):
                response.answer = (response.answer or "").rstrip() + note
        elif actions and actions[0].label:
            # Confirm destination in the visible answer without claiming success before the UI runs.
            act = actions[0]
            if act.type == "show_line":
                note = f"\n\nI'll show this variation on the board: {act.label}."
                if act.variation_id:
                    ctx.last_shown_variation_id = act.variation_id
                    WORKING_CONTEXT.save(req.player_id, req.session_id, key, ctx)
            else:
                note = f"\n\nI'll move the board to {act.label}."
            if note.strip() not in (response.answer or ""):
                response.answer = (response.answer or "").rstrip() + note
        return response

    # ---------------------------------------------------------------- fallback

    def _fallback(self, pos: dict[str, Any], tools: ChessTools, model: str) -> CoachResponse:
        facts = [d for d in (describe_fact(f) for f in pos["facts"]) if d]
        text = "I couldn't put together an explanation that passed verification, so here is only what the chess service confirms. "
        text += (" ".join(f"{d}." for d in facts[:4])) if facts else "There are no checks, pins, hanging pieces or open files in this position."
        text += " Try asking a narrower question, for example about one move."
        return CoachResponse(answer=text, annotations=BoardAnnotations(), claims=[], tools_used=tools.used, model=model, tier="fallback")

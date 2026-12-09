"""Game Explanations orchestrator (Phase 9C).

Progressive workflow:
  A ingest review evidence → B/C select moments → D investigate (shared tools/budgets)
  → E/F/G synthesize narrative + lessons → H store for follow-ups.

One primary LLM investigation/synthesis pass (not one LLM call per moment).
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Any

from ..config import Settings
from ..llm.base import LLMAdapter, LLMUsage
from ..memory import DEFAULT_DEPTH, DEFAULT_LEVEL, PlayerMemory
from ..game import GameReplay
from ..tools import TOOL_DEFINITIONS, ChessTools
from ..verification import ClaimChecker
from .artifact import empty_artifact
from .budgets import ExplanationBudgets
from .compact import overview_text
from .prompts import EXPLANATION_OUTPUT_SCHEMA, explanation_system_prompt, explanation_user_packet
from .selection import select_instructional_moments
from .store import ExplanationStore

log = logging.getLogger("coach.game_explanations")


class BudgetedToolHost:
    """Wrap ChessTools.run with shared explanation budgets."""

    def __init__(self, host: ChessTools, budgets: ExplanationBudgets):
        self.host = host
        self.budgets = budgets

    async def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if not self.budgets.allow_tool(name):
            return {
                "error": "Game explanation investigation budget exhausted.",
                "budget": self.budgets.snapshot(),
                "orchestration_note": "Provide a useful partial explanation from evidence already gathered.",
            }
        out = await self.host.run(name, args)
        self.budgets.record_tool(name)
        return out


class GameExplanationOrchestrator:
    def __init__(
        self,
        settings: Settings,
        chess: Any,
        llm: LLMAdapter,
        memory: PlayerMemory | None,
        store: ExplanationStore,
    ):
        self.settings = settings
        self.chess = chess
        self.llm = llm
        self.memory = memory
        self.store = store
        self.replay = GameReplay(chess)

    async def start(self, req: dict[str, Any]) -> dict[str, Any]:
        perspective = req.get("perspective") or "observer"
        review = req.get("review_report") or {}
        game = req.get("game") or {}
        analysis_job_id = req.get("analysis_job_id")
        game_id = game.get("game_id") or review.get("game_id")
        revision_id = game.get("revision_id") or review.get("revision_id")

        existing = None
        if not req.get("force"):
            existing = self.store.find_compatible(
                game_id=game_id,
                revision_id=revision_id,
                analysis_job_id=analysis_job_id,
                perspective=perspective,
            )
        if existing and not req.get("prioritize_ply"):
            art = existing["artifact"]
            return {"explanation_id": art["explanation_id"], "status": art.get("status"), "reused": True, "artifact": art}

        player_id = req.get("player_id") or "p_anonymous"
        personalization = self._personalization(player_id, perspective)
        # Depth preference influences instructional breadth (not chess truth).
        max_moments = int(req.get("max_moments") or 0) or None
        if max_moments is None:
            depth = (personalization.get("explanation_depth") or DEFAULT_DEPTH).lower()
            max_moments = {"brief": 4, "standard": 6, "deep": 8}.get(depth, 6)
        art = empty_artifact(
            explanation_id=uuid.uuid4().hex[:12],
            game_id=game_id,
            revision_id=revision_id,
            analysis_job_id=analysis_job_id,
            review_methodology=review.get("methodology_version"),
            perspective=perspective,
            personalization=personalization,
        )
        art["config"] = {
            "max_moments": max_moments,
            "model_fast": self.settings.fast.model,
            "model_deep": self.settings.deep.model,
            "openai_base_url": __import__("os").environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1",
            "provider_note": self._provider_note(),
        }
        req = {**req, "max_moments": max_moments}
        eid = self.store.create(art, request=req)
        # Run inline (no separate worker infra). Caller may await or fire-and-forget.
        return await self.run(eid)

    async def run(self, explanation_id: str) -> dict[str, Any]:
        job = self.store.get(explanation_id)
        if not job:
            return {"error": {"code": "not_found", "message": "Unknown explanation id"}}
        req = job["request"]
        art = job["artifact"]
        started = time.monotonic()
        stages: dict[str, int] = {}
        budgets = ExplanationBudgets(max_moments=int(req.get("max_moments") or 6))

        try:
            t0 = time.monotonic()
            art["status"] = "selecting"
            self.store.update_artifact(explanation_id, art)

            moments, episodes, compact = select_instructional_moments(
                req.get("review_report") or {},
                perspective=req.get("perspective") or "observer",
                max_moments=budgets.max_moments,
                personalization=art.get("personalization_used"),
                prioritize_ply=req.get("prioritize_ply"),
                game=req.get("game"),
                mainline_uci=req.get("mainline_uci") or (req.get("game") or {}).get("mainline_uci"),
                start_fen=req.get("start_fen") or (req.get("game") or {}).get("start_fen"),
            )
            art["selected_moments"] = moments
            art["episodes"] = episodes
            art["overview"] = {
                "text": overview_text(compact, perspective=req.get("perspective") or "observer"),
                "opening": compact.get("opening"),
                "result": compact.get("result"),
                "accuracy": compact.get("accuracy"),
                "classification_counts": compact.get("classification_counts"),
            }
            art["diagnostics"]["moments_selected"] = len(moments)
            art["diagnostics"]["evidence_reused"] = len(moments)  # each carries review_snapshot
            stages["select_ms"] = int((time.monotonic() - t0) * 1000)

            if self.store.cancel_requested(explanation_id):
                art["status"] = "cancelled"
                budgets.cancelled = True
                self._finalize(art, budgets, stages, started)
                self.store.update_artifact(explanation_id, art)
                return {"explanation_id": explanation_id, "status": "cancelled", "artifact": art}

            if not moments:
                art["status"] = "partial"
                art["user_facing"] = {
                    "title": "Game Explanations",
                    "summary": "No instructional moments were selected from the available review evidence.",
                    "sections": [],
                }
                art["uncertainty"].append("empty_moment_selection")
                self._finalize(art, budgets, stages, started)
                self.store.update_artifact(explanation_id, art)
                return {"explanation_id": explanation_id, "status": "partial", "artifact": art}

            art["status"] = "investigating"
            self.store.update_artifact(explanation_id, art)

            t1 = time.monotonic()
            synthesis = await self._investigate_and_synthesize(
                req=req,
                art=art,
                compact=compact,
                moments=moments,
                budgets=budgets,
            )
            stages["investigate_synthesize_ms"] = int((time.monotonic() - t1) * 1000)

            if self.store.cancel_requested(explanation_id) or budgets.cancelled:
                art["status"] = "cancelled"
                self._finalize(art, budgets, stages, started)
                self.store.update_artifact(explanation_id, art)
                return {"explanation_id": explanation_id, "status": "cancelled", "artifact": art}

            art["status"] = "verifying"
            self.store.update_artifact(explanation_id, art)
            t2 = time.monotonic()
            await self._apply_synthesis(art, moments, synthesis, budgets)
            stages["verify_ms"] = int((time.monotonic() - t2) * 1000)

            art["status"] = "completed" if not art.get("uncertainty") else "partial"
            if budgets.notes:
                art["uncertainty"].extend([f"budget:{n}" for n in budgets.notes if n not in art["uncertainty"]])
                if any("exhausted" in n for n in budgets.notes) and art["status"] == "completed":
                    art["status"] = "partial"

            self._build_user_facing(art)
            self._finalize(art, budgets, stages, started)
            self.store.update_artifact(explanation_id, art)
            return {"explanation_id": explanation_id, "status": art["status"], "artifact": art, "reused": False}

        except Exception as exc:
            log.exception("game explanation failed")
            art["status"] = "failed"
            art["error"] = str(exc)
            self._finalize(art, budgets, stages, started)
            self.store.update_artifact(explanation_id, art)
            return {"explanation_id": explanation_id, "status": "failed", "artifact": art, "error": str(exc)}

    @staticmethod
    def _provider_note() -> str:
        import os

        base = (os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        if "openrouter.ai" in base.lower():
            return "MISCONFIGURED: OPENAI_BASE_URL points at OpenRouter; Phase 9 requires Direct OpenAI."
        if "api.openai.com" in base.lower():
            return "Direct OpenAI API"
        return f"OpenAI-compatible base URL: {base}"

    def _personalization(self, player_id: str, perspective: str) -> dict[str, Any]:
        out: dict[str, Any] = {
            "player_id": player_id,
            "perspective": perspective,
            "level": DEFAULT_LEVEL,
            "explanation_depth": DEFAULT_DEPTH,
            "recurring_themes": [],
            "source": "defaults",
        }
        if not self.memory or player_id == "p_anonymous":
            return out
        try:
            profile = self.memory.profile(player_id)
            out["level"] = profile.get("level") or DEFAULT_LEVEL
            out["explanation_depth"] = profile.get("explanation_depth") or DEFAULT_DEPTH
            out["rating"] = profile.get("rating")
            # Recurring mistakes from player memory — demonstrated, not inferred from this game alone.
            mistakes = profile.get("recurring_mistakes") or []
            themes = []
            if isinstance(mistakes, list):
                for row in mistakes[:12]:
                    if isinstance(row, dict) and row.get("theme"):
                        themes.append(str(row["theme"]))
                    elif isinstance(row, str):
                        themes.append(row)
            out["recurring_themes"] = themes[:8]
            out["source"] = "player_memory"
        except Exception:
            out["source"] = "defaults_after_memory_error"
        return out

    async def _investigate_and_synthesize(
        self,
        *,
        req: dict[str, Any],
        art: dict[str, Any],
        compact: dict[str, Any],
        moments: list[dict[str, Any]],
        budgets: ExplanationBudgets,
    ) -> dict[str, Any]:
        start_fen = compact.get("start_fen")
        mainline = list(compact.get("mainline_uci") or [])
        # Displayed position for the request: end of game (or current). Tools register historical plies.
        position = {"start_fen": start_fen, "moves": mainline}
        pos = await self.chess.position(position)
        fen = pos["position"]["fen"]
        game_sans = await self.replay.sans(position)

        player_id = req.get("player_id") or "p_anonymous"
        pers = art.get("personalization_used") or {}
        level = pers.get("level") or DEFAULT_LEVEL
        depth = pers.get("explanation_depth") or DEFAULT_DEPTH
        limits = {"depth": 12}

        engine_real = True
        try:
            engine_real = ((await self.chess.health()).get("engine") or {}).get("name") != "mock"
        except Exception:
            engine_real = False

        host = ChessTools(
            self.chess,
            position,
            fen,
            limits,
            engine_real,
            player_color=None if (req.get("perspective") or "observer") == "observer" else req.get("perspective"),
            game_sans=game_sans,
            question="Explain this game with evidence-grounded mechanisms and lessons.",
            knowledge_enabled=self.settings.knowledge_enabled,
            knowledge_limit=self.settings.knowledge_limit,
            opening_enabled=self.settings.opening_context_enabled,
            endgame_enabled=self.settings.endgame_context_enabled,
            endgame_tablebase_review=self.settings.endgame_tablebase_review,
        )
        # Prefetch historical plies for selected moments so investigations use correct roots.
        for m in moments:
            ply = int(m["ply"])
            try:
                await host.run(
                    "register_game_position",
                    {"ply": ply, "description": f"explanation moment ply {ply}", "set_active": False},
                )
            except Exception:
                pass

        budgeted = BudgetedToolHost(host, budgets)
        tools = [
            t
            for t in TOOL_DEFINITIONS
            if t["name"]
            not in {
                "review_game",  # legacy full-game habit scan; we already have Game Review evidence
            }
        ]

        if not budgets.allow_llm():
            return self._fallback_synthesis(moments, compact)

        mode = (req.get("mode") or "full").lower()
        summary_mode = mode == "summary"
        # Progressive Start Review: narrative from compact evidence; deeper tools on demand via coach.
        active_tools = [] if summary_mode else tools
        max_rounds = 0 if summary_mode else budgets.max_tool_rounds_per_llm
        model = self.settings.fast.model if summary_mode else self.settings.deep.model
        effort = self.settings.fast.effort if summary_mode else self.settings.deep.effort

        budgets.record_llm()
        usage = LLMUsage()
        result = await self.llm.run(
            model=model,
            effort=effort,
            system=explanation_system_prompt(level, depth),
            messages=[
                {
                    "role": "user",
                    "content": explanation_user_packet(
                        overview=art["overview"]["text"],
                        compact_summary={**compact, "perspective": req.get("perspective")},
                        moments=moments,
                        personalization=pers,
                        prioritize_ply=req.get("prioritize_ply"),
                    )
                    + (
                        "\n\nMode: progressive game summary. Produce a concise evidence-grounded overview "
                        "and instructional priorities from the compact review packet and selected moments. "
                        "Do not invent causal stories. Deeper per-move investigation happens later in chat."
                        if summary_mode
                        else ""
                    ),
                }
            ],
            tools=active_tools,
            execute=budgeted.run,
            output_schema=EXPLANATION_OUTPUT_SCHEMA,
            max_tool_rounds=max_rounds,
        )
        usage.add(result.usage)
        art["diagnostics"]["llm_calls"] = budgets.llm_calls
        art["diagnostics"]["input_tokens"] = usage.input_tokens
        art["diagnostics"]["output_tokens"] = usage.output_tokens
        art["diagnostics"]["reasoning_tokens"] = usage.reasoning_tokens
        try:
            from ..pricing import cost_usd as _cost_usd

            art["diagnostics"]["cost_usd"] = _cost_usd(self.settings.deep.model, usage)
        except Exception:
            art["diagnostics"]["cost_usd"] = None
        art["diagnostics"]["skill_invocations"] = dict(budgets.skill_invocations)
        art["diagnostics"]["additional_engine_searches"] = budgets.engine_searches
        art["diagnostics"]["moments_investigated"] = len(moments)
        art["model"] = self.settings.deep.model
        art["_tool_host"] = host  # transient for verification
        art["_usage"] = usage
        return result.output or {}

    def _fallback_synthesis(self, moments: list[dict[str, Any]], compact: dict[str, Any]) -> dict[str, Any]:
        return {
            "narrative_summary": overview_text(compact, perspective="observer")
            + " LLM budget exhausted before synthesis; showing review-grounded stubs only.",
            "moments": [
                {
                    "moment_id": m["moment_id"],
                    "explanation": (
                        f"Review labeled {m.get('classification_label')} at ply {m['ply']} ({m.get('san')}). "
                        f"Open question: {m.get('investigation_question')} Evidence was insufficient to complete AI investigation."
                    ),
                    "mechanism": None,
                    "why_it_matters": "Selected as an instructional candidate from Game Review evidence.",
                    "actual_vs_alternative": (m.get("review_snapshot") or {}).get("best_alt_san"),
                    "principle": None,
                    "principle_exception": None,
                    "classification_support": "not_assessed",
                    "discrepancy_note": None,
                    "uncertainty": "Investigation incomplete due to budget limits.",
                    "claims": [],
                }
                for m in moments
            ],
            "connections": [],
            "lessons": [],
            "strengths": [],
            "improvement_priorities": [],
            "uncertainty": ["llm_budget_exhausted_before_synthesis"],
            "claims": [],
        }

    async def _apply_synthesis(
        self,
        art: dict[str, Any],
        moments: list[dict[str, Any]],
        synthesis: dict[str, Any],
        budgets: ExplanationBudgets,
    ) -> None:
        by_id = {m["moment_id"]: m for m in moments}
        for row in synthesis.get("moments") or []:
            mid = row.get("moment_id")
            m = by_id.get(mid)
            if not m:
                continue
            m["status"] = "explained"
            m["findings"] = [
                {
                    "kind": "explanation",
                    "text": row.get("explanation"),
                    "mechanism": row.get("mechanism"),
                    "why_it_matters": row.get("why_it_matters"),
                    "actual_vs_alternative": row.get("actual_vs_alternative"),
                }
            ]
            if row.get("principle"):
                m["principles"] = [{"statement": row["principle"], "support": "model_with_tools"}]
            if row.get("principle_exception"):
                m["principle_exceptions"] = [{"statement": row["principle_exception"]}]
            if row.get("mechanism"):
                m["mechanisms"] = [{"description": row["mechanism"]}]
            support = row.get("classification_support") or "not_assessed"
            if support == "unsupported" or row.get("discrepancy_note"):
                m["classification_discrepancy"] = {
                    "stored_label": m.get("classification_label"),
                    "support": support,
                    "note": row.get("discrepancy_note"),
                }
                art["classification_notes"].append(
                    {
                        "moment_id": mid,
                        "stored_label": m.get("classification_label"),
                        "support": support,
                        "note": row.get("discrepancy_note"),
                    }
                )
            if row.get("uncertainty"):
                m["uncertainty"].append(row["uncertainty"])
            # Attach best-alt playable hint from review (not claimed verified here).
            snap = m.get("review_snapshot") or {}
            if snap.get("best_alt_pv_san"):
                m["alternatives"] = [
                    {
                        "san": snap.get("best_alt_san"),
                        "pv_san": snap.get("best_alt_pv_san"),
                        "source": "game_review_snapshot",
                        "note": "Representative alternative from stored review evidence; not automatically forced.",
                    }
                ]

        art["selected_moments"] = moments
        art["narrative"] = {
            "summary": synthesis.get("narrative_summary"),
            "support": "llm_with_tools",
        }
        art["connections"] = synthesis.get("connections") or []
        art["lessons"] = synthesis.get("lessons") or []
        art["strengths"] = synthesis.get("strengths") or []
        art["improvement_priorities"] = synthesis.get("improvement_priorities") or []
        art["uncertainty"].extend(synthesis.get("uncertainty") or [])

        # Claim verification via ClaimChecker (SAN→UCI, historical position_id, after-lines).
        # Do NOT POST raw LLM claims to /v1/verify — that caused ChessApiError 422 in Phase 9C.
        host = art.pop("_tool_host", None)
        claims = list(synthesis.get("claims") or [])
        for row in synthesis.get("moments") or []:
            claims.extend(row.get("claims") or [])
        claims = [c for c in claims if isinstance(c, dict) and c.get("type")][:16]
        verified: list[dict[str, Any]] = []
        summary = {
            "submitted": len(claims),
            "supported": 0,
            "refuted": 0,
            "unverifiable": 0,
            "unresolved": 0,
            "revision_attempts": 0,
            "api_verify_batches": 0,
        }
        if host and claims:
            budgets.verification_attempts += 1
            summary["revision_attempts"] = 0  # no silent success; revision LLM gated by credits/budgets
            art["diagnostics"]["verification_attempts"] = budgets.verification_attempts
            checker = ClaimChecker(
                self.chess,
                host.position,
                host.limits,
                resolve_root=host.resolve_position_ref,
                default_start_fen=host.position.get("start_fen"),
            )
            try:
                checked = await checker.check(claims)
                summary["api_verify_batches"] = 1
                for c in checked:
                    row = {
                        "text": c.text,
                        "checked": c.checked,
                        "verdict": (c.result or {}).get("verdict"),
                        "reason": (c.result or {}).get("reason"),
                        "id": (c.result or {}).get("id"),
                    }
                    verified.append(row)
                    v = row["verdict"]
                    if v == "supported":
                        summary["supported"] += 1
                    elif v == "refuted":
                        summary["refuted"] += 1
                    elif v == "unverifiable":
                        summary["unverifiable"] += 1
                    else:
                        summary["unresolved"] += 1
                unsupported = summary["refuted"] + summary["unverifiable"] + summary["unresolved"]
                if unsupported:
                    art["uncertainty"].append(
                        f"claim_verification:{unsupported}_of_{len(verified)}_not_supported"
                    )
                    # Qualify affected moment findings without inventing new chess claims.
                    for m in moments:
                        if m.get("findings"):
                            m.setdefault("uncertainty", []).append(
                                "Some structured claims were not fully supported; treat prose cautiously."
                            )
                # Attach verified playable lines when present (from legal_line / legal_move).
                for cid, steps in (checker.lines or {}).items():
                    if not steps:
                        continue
                    # Find a matching verified supported claim.
                    hit = next((v for v in verified if v.get("id") == cid and v.get("verdict") == "supported"), None)
                    if not hit:
                        continue
                    art.setdefault("playable_verified_lines", []).append(
                        {
                            "claim_id": cid,
                            "title": hit.get("text"),
                            "start_fen": checker.line_start_fen.get(cid),
                            "steps": steps,
                        }
                    )
            except Exception as exc:
                log.exception("game explanation claim verification failed")
                art["uncertainty"].append(f"claim_verification_failed:{type(exc).__name__}:{exc}")
        elif claims and not host:
            art["uncertainty"].append("claim_verification_skipped:no_tool_host")
            summary["unresolved"] = len(claims)
        art["verified_claims"] = verified
        art["claim_verification_summary"] = summary
        art["diagnostics"]["claim_verification"] = summary
        art["diagnostics"]["api_accounting"] = {
            "note": (
                "llm_calls = complete agent invocations that hit the model API; "
                "tool_calls = individual ChessTools executions shared across moments; "
                "engine_searches = subset of tools that request Stockfish; "
                "verification_attempts = ClaimChecker passes (may batch multiple /v1/verify calls); "
                "token counts are from the model usage object when provided."
            ),
            "llm_calls": art["diagnostics"].get("llm_calls"),
            "tool_calls": budgets.tool_calls,
            "engine_searches": budgets.engine_searches,
            "verification_attempts": budgets.verification_attempts,
            "input_tokens": art["diagnostics"].get("input_tokens"),
            "output_tokens": art["diagnostics"].get("output_tokens"),
            "reasoning_tokens": art["diagnostics"].get("reasoning_tokens"),
            "cost_usd": art["diagnostics"].get("cost_usd"),  # None means unknown, not zero
        }
        if art["diagnostics"].get("cost_usd") == 0.0:
            # Prefer unknown over a misleading zero when pricing cannot be resolved.
            art["diagnostics"]["cost_usd"] = None
            art["diagnostics"]["api_accounting"]["cost_usd"] = None
        art.pop("_usage", None)

    def _build_user_facing(self, art: dict[str, Any]) -> None:
        sections = []
        if art.get("narrative") and art["narrative"].get("summary"):
            sections.append({"id": "overview", "title": "Game overview", "body": art["narrative"]["summary"]})
        for m in art.get("selected_moments") or []:
            finding = (m.get("findings") or [{}])[0]
            sections.append(
                {
                    "id": m["moment_id"],
                    "title": f"Ply {m['ply']}: {m.get('san') or ''} ({m.get('classification_label') or 'moment'})",
                    "body": finding.get("text") or m.get("investigation_question"),
                    "ply": m["ply"],
                    "moment_id": m["moment_id"],
                }
            )
        if art.get("lessons"):
            lesson_txt = "\n".join(
                f"- {L.get('title')}: {L.get('what_to_notice')}" for L in art["lessons"][:6]
            )
            sections.append({"id": "lessons", "title": "Lessons", "body": lesson_txt})
        art["user_facing"] = {
            "title": "Game Explanations",
            "summary": (art.get("narrative") or {}).get("summary"),
            "sections": sections,
        }

    def _finalize(
        self,
        art: dict[str, Any],
        budgets: ExplanationBudgets,
        stages: dict[str, int],
        started: float,
    ) -> None:
        art["diagnostics"]["budget"] = budgets.snapshot()
        art["diagnostics"]["stages_ms"] = stages
        art["diagnostics"]["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        art["diagnostics"]["cancelled"] = budgets.cancelled or art.get("status") == "cancelled"
        art["diagnostics"]["skill_invocations"] = dict(budgets.skill_invocations)
        art["diagnostics"]["additional_engine_searches"] = budgets.engine_searches
        art["diagnostics"]["llm_calls"] = budgets.llm_calls

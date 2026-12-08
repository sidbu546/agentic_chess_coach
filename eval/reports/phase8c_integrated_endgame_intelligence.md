# Phase 8C — Integrated Endgame Intelligence

**Branch:** `jitarth/phase8c-integrated-endgame-intelligence`  
**Base:** Phase 8B `26da3a1` / feature `8f44d14`  
**Contract:** analysis-schema **v0.6.0** (reused; no breaking bump required)  
**Date:** 2026-12-08  

Stopping point: validated coach integration checkpoint. Phase 8D **not** started.

---

## A. Coach integration architecture

Endgame Paths A–D are **policy variants of the main `CoachAgent.ask` loop**, not agents.

| Path | Name | Behavior |
| --- | --- | --- |
| A | `factual_direct` | Deterministic answer from terminal status / material / tablebase probe when it fully resolves the question (0 LLM) |
| B | `conceptual_technique` | Prefetch `/v1/endgame-context`; synthesis LLM; no Stockfish/TB by default; bounded `request_endgame_escalation` |
| C | `tablebase_supported` | Prefetch endgame context + optional `/v1/tablebase-probe`; engine skills gated unless escalated |
| D | `engine_assisted` | Prefetch + Phase 6 skills (ReviewMove, etc.) with optional TB overlay |

Shared utilities: `endgame_intent.resolve_domain_routes` (opening vs endgame precedence by question evidence), `InvestigationState` endgame budgets, chess client methods mirroring opening-context.

---

## B. Service and contract changes

**Coach**

- `chess_client.py`: `endgame_context`, `tablebase_probe`
- `endgame_intent.py`, `endgame_factual.py`
- `agent.py`: domain routing, Path A early return, prefetch, prompt injection
- `tools.py`: `endgame_context`, `tablebase_probe`, `request_endgame_escalation`; TB-aware `review_move` overlay; combined skill gates
- `investigation.py`: endgame budgets, escalation, TB cache
- `verification.py` / `prompts.py`: tablebase claim types
- `config.py` / `.env.example`: `COACH_ENDGAME_*` flags

**Contract:** unchanged at v0.6.0 (endpoints already present from 8A/8B).

---

## C. Shared intent routing

Deterministic regex/heuristic router (no router LLM).

- Technique names (Lucena, Philidor, opposition, …) and endgame domain tokens
- “Teach Lucena” on startpos → Path B general technique (reference ≠ board)
- “Is this Lucena?” → position-specific named_theoretical (+ TB when low material)
- Low-material alone does **not** force endgame teaching
- Opening vs endgame: evidence weights; technique names beat generic opening tokens; mixed “both” when warranted

---

## D. Execution paths and dynamic escalation

Initial path is a starting policy. `request_endgame_escalation(reason)`:

- Grants at most once per request
- Refuses empty / provisional-only reasons (`needs_live_investigation` alone)
- Raises `endgame_max_skill_calls` and records reason in traces (`endgame_escalations`, `endgame_budget_notes`)
- Reuses prior endgame/TB evidence

Conceptual teaching stays inexpensive without escalation.

---

## E. Technique-first synthesis

Prompt policy asks for objectives, outcome/estimate, applicable technique, milestones, next objective, candidates, defense, short trajectory, failure conditions — **selected by the question**, not a fixed nine-point dump.

Distinguishes requested teaching reference vs actual board.

---

## F. Tablebase-aware ReviewMove

Existing `review_move` unchanged when TB disabled / high piece counts.

When enabled, `_attach_tablebase_review` adds `tablebase_evidence` with:

- root WDL / normalized license / clock interpretation
- `relation_to_root`, `outcome_transition` (preserved / worsened / …)
- explicit note that engine verdicts remain separate

Does not force TB categories into centipawn fields.

---

## G. Outcome preservation versus instructional preference

Prompt + TB overlay notes:

- Win-preserving ≠ pedagogically best
- Geometric milestone progress ≠ sound if outcome worsens
- DTZ/DTM not used as teaching rank

---

## H. Verification and evidence reuse

Coach claim types extended: `tablebase_wdl`, `outcome_preserving_move`, `outcome_worsening_move`, `tablebase_unique_winning_move` (forwarded to chess-engine verify).

TB probe results cached on `InvestigationState.tablebase_cache`; identical tool calls reuse without re-probing.

---

## I. Shared request budgets

| Budget | Enforcement |
| --- | --- |
| Endgame context fetches | `endgame_max_fetches` (default 1) |
| TB probes (coach request) | `endgame_max_tb_probes` (default 4); nested server `ProbeBudget` still shared inside chess-engine |
| Engine skills | `endgame_max_skill_calls` + escalation grant |
| Tool rounds | `COACH_ENDGAME_MAX_TOOL_ROUNDS` for conceptual/TB paths |

Nested operations do not silently reset coach-level counters; TB cache prevents duplicate identical probes.

---

## J. Graceful fallback

Unavailable TB → factual Path A may fall through to synthesis; probe status/failure exposed in context. Endgame coach remains usable via recognition/technique packages without tables. Stockfish assessments are not labeled as exact WDL.

---

## K. Context projections

Prefetch uses Phase 8B projections (`general_technique`, `named_theoretical`, `position_technique`, `outcome_inquiry`, `candidate_comparison`, `defensive_technique`, …). Compact `prompt_text` / `prompt_context` injected; library not dumped. Serialized prompt bytes recorded when meta provides them.

---

## L. Diagnostic cases and actual outputs

`eval/framework/experiments/phase8c/run_diagnostics.py` → `diagnostics_output.json` (**15** frozen cases).

Representative results (mock chess API + QueueLLM; **not** live LLM):

| Case | Endgame path | LLM calls | Notes |
| --- | --- | --- | --- |
| Terminal checkmate | factual_direct | 0 | `deterministic-endgame` |
| Opposition / KR mate / Lucena teach | conceptual_technique | 1 | endgame-context prefetch |
| Is this Lucena / TB result | tablebase_supported / factual | 0–1 | exact classification Path A when applicable |
| Move critique with Qg7 | engine_assisted | 1 | ReviewMove-capable path |

Full traces preserved in diagnostics JSON (`route`, `tools_used`, `context_bytes`, `answer_preview`).

---

## M. Computational measurements

| Metric | Observed (diagnostics / tests) |
| --- | --- |
| Diagnostics wall time (15 cases) | ~752 ms |
| Path A LLM calls | 0 |
| Path B typical LLM calls | 1 (scripted) |
| Stockfish on conceptual path | 0 (meta) |
| Coach unit/integration tests | 134 passed |
| Chess-engine endgames + fixtures | 97 passed |

Live provider cost: **not measured** (credentials unavailable) — not reported as zero.

---

## N. Live LLM availability and limitations

`OPENAI_API_KEY` unset in this environment. Inspected once; no repeated auth attempts.

- Deterministic Path A + routing/budgets validated for real
- Synthesis exercised with **QueueLLM/scripted** responses
- Live teaching quality **unvalidated**
- Mocked answers are **not** described as model-generated coaching

Underlying model settings unchanged (`COACH_MODEL_*` defaults preserved).

---

## O. Regression results

| Suite | Result |
| --- | --- |
| `services/coach/tests/` | **134 passed** |
| `services/chess-engine/tests/endgames` + contract fixtures | **97 passed** |
| Opening routing/budgets | preserved |
| Endgame intent/budgets/coach Path A | new tests green |

Feature flags / frozen eval artifacts untouched. Unrelated dirty `eval/` trees not committed.

---

## P. Phase 8D integration readiness

Ready for 8D to deepen:

- Complex conversion / transition investigation
- Richer bridge-building and defensive-resource resolution
- Selective Stockfish policies for TB-miss / multi-piece endings
- Stronger cumulative cross-skill accounting in eval harnesses

Coach already exposes escalation + TB overlay hooks without a parallel agent.

---

## Q. Changed files, branch and commit

**Branch:** `jitarth/phase8c-integrated-endgame-intelligence`

Primary files under `services/coach/coach/` (`endgame_intent.py`, `endgame_factual.py`, `agent.py`, `tools.py`, `investigation.py`, `verification.py`, `prompts.py`, `config.py`, `chess_client.py`), tests, `eval/framework/experiments/phase8c/`, this report.

**Commit:** `4683715` — Add Phase 8C integrated endgame coach intelligence.

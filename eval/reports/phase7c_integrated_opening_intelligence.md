# Phase 7C — Integrated Opening Intelligence and Efficient Coaching

**Branch:** `jitarth/phase7c-opening-coach-integration`  
**Commit:** `d5a2aeb`  
**Base:** Phase 7B `jitarth/phase7b-opening-conceptual` (`5eaa866` / `6ce241a`)  
**Status:** Validated implementation checkpoint (no Phase 7D; no formal eval restart; LLM unchanged)

---

## A. Coach integration architecture

Opening intelligence is **not** a separate agent. It reuses the existing coach loop:

1. Validate position via `/v1/position`
2. Deterministic `route_opening_intent` (no router LLM)
3. Prefetch `/v1/opening-context` when opening-related
4. **Path A** may return immediately with a deterministic answer (0 LLM)
5. Otherwise one (or revised) LLM synthesis with trimmed tools + budgets
6. Existing `/v1/verify` for mechanical claims

Key modules:

| Layer | Files |
| --- | --- |
| Contract | `packages/analysis-schema/openapi.yaml` v0.4.0 |
| Engine service | `handlers/opening_context.py`, `openings/service.py`, `openings/prompt_context.py` |
| Coach routing | `coach/opening_intent.py` |
| Coach loop | `coach/agent.py`, `coach/tools.py`, `coach/prompts.py`, `coach/config.py`, `coach/investigation.py` |
| Client | `coach/chess_client.py` → `opening_context` |

Feature flag: `COACH_OPENING_CONTEXT` (default on). Caps: `COACH_OPENING_MAX_SKILLS`, `COACH_OPENING_MAX_TOOL_ROUNDS`.

---

## B. Service contracts

`POST /v1/opening-context` (rules tag; no Stockfish):

**Request (all optional fields):** `position`, `sans`, `question`, `projection`, `execution_path`, `opening_query`, `contrast_with`, `entry_id`, `contrast_entry_id`, `include_trajectories`.

**Response:** `schema_version`, rich `package`, compact `prompt_context`, `prompt_text`, optional `direct_answer`, `name_resolution`, `meta` (`llm_calls=0`, `stockfish_searches=0`, byte sizes, timing).

**Critical semantics:** `opening_query` resolves a **requested opening reference** independently of the board. The package records both `requested_opening` and `board_opening` so French questions are not overridden by an Italian board.

Contract bumped **0.3.0 → 0.4.0** (additive). Mock returns a valid placeholder when the catalog graph is unavailable.

---

## C. Intent routing and execution paths

Deterministic regex/heuristic router (`opening_intent.py`):

| Path | When | Behavior |
| --- | --- | --- |
| **A direct_lookup** | Identity / ECO questions | Prefetch identity projection; return `direct_answer` with **0 LLM** when unambiguous |
| **B conceptual_synthesis** | Ideas, plans, comparisons, recommendations | Prefetch projection; strip Stockfish skills; target **1 synthesis LLM** |
| **C active_investigation** | Soundness, tactics, unusual deviations, concrete breaks | Prefetch + allow ≤`max_skill_calls` (default 2) existing Phase 6 skills |
| **none** | Unrelated / pure move-review without opening teaching | Existing coach behavior unchanged |

Move-review questions are **not** forced into opening mode. Opening-name mentions alone do not force opening mode for pure tactics.

---

## D. Prompt-facing context construction

Internal 7B packages remain ~7–16 KB. Phase 7C adds `prompt_facing_context` progressive disclosure:

- Identification: identity slice only (~1–2 KB typical)
- Teaching: selected concepts, structure matches, ≤2 trajectories, uncertainty
- Avoids full DVE dumps, suppressed-card dumps, trajectory trees, redundant provenance

Measured on the frozen 16-question diagnostic set: prompt contexts typically **~1.3–7.6 KB**.

---

## E. Conceptual synthesis policy

Prompt guidance instructs the coach to prioritize distinctive idea → commitment/trade-off → board relationships → structures → both-side plans → critical decisions → illustrative lines → exceptions — **selected by question**, not a fixed template.

DVE = mechanical evidence; concept cards = conditional `SOURCE_SUPPORTED_DRAFT` guidance; trajectories = illustrative, not frequency/best/forced.

LLM priors may fill conceptual gaps with uncertainty; inventing names/ECO/frequencies/defining lists is forbidden.

---

## F. Variation comparisons and trajectories

Contrast via `contrast_with` / `contrast_entry_id` attaches compact peer piece-map deltas (Stockfish unused). Trajectories included when helpful; provenance preserved; legal replay validated upstream in 7B.

---

## G. Selective investigation and budgets

Path A/B: engine skills (`analyze_*`, `review_move`, `compare_moves`) **hard-gated**.  
Path C: `InvestigationState.opening_max_skill_calls` (default 2); exhaustion recorded.  
Tool rounds reduced for opening modes. Evidence reuse notes preserved from Phase 6B.

Explorer / historical statistics: **deferred** (`meta.explorer_deferred=true`).

---

## H. Verification and provenance

Existing claim verification unchanged for mechanical facts. Opening conceptual content remains `SOURCE_SUPPORTED_DRAFT` unless later promoted. No fabricated citations. Structure match ≠ verified plan applicability (stated in prompt notes).

---

## I. Obscure and unsupported openings

Fallback: identity + defining sequence (when resolved) + DVE-lite + general concepts + uncertainty. Latvian/Grob diagnostics show sparse cards without inventing family plans. ~25% catalog names without family association remain coverage gaps for future enrichment (not bulk essay generation).

---

## J. Representative coaching answers

Frozen questions: `eval/framework/experiments/phase7c/questions.json`  
Raw diagnostics: `eval/reports/_phase7c_diagnostics.json`

**Live LLM Path B/C answers were not executed in this environment** (`OPENAI_API_KEY` absent). Validated instead:

### Path A (live via coach + mock/real opening-context)

Coach test `test_opening_direct_lookup_zero_llm`: identity question → `llm_calls=0`, `model=deterministic-opening`, non-empty answer.

Example deterministic direct answer (real catalog, Italian path):

> Position/name identity with ECO and defining sequence from catalog (see diagnostic `q01_identify.direct_answer`).

### Path B/C evidence packages (deterministic)

| ID | Routed path | Distinctive evidence (concepts) |
| --- | --- | --- |
| q01 | A | Italian identity |
| q02 | B | Italian ideas + quiet/sharp + future center |
| q03 | B | **French** concepts with Italian **board_opening** separated |
| q04–q07 | B | Italian quiet/sharp; Najdorf/Classical; Dragon/Accel; Sveshnikov |
| q08–q10 | B | QGD / French Advance / KID family+structure signals |
| q11–q12 | B | Sparse obscure fallback |
| q13–q15 | C | Deviation / KG sac / unsound-break investigation routing |
| q16 | B | Recommendation framing |

Intent path match rate on frozen set: **16/16 (1.0)** after narrow routing fixes.

---

## K. Diagnostic failures and corrections

During implementation:

1. Broad variation substrings falsely activated across families → tightened in 7B; 7C router avoids over-triggering move-review.
2. Requested-vs-board confusion → explicit dual fields + uncertainty note.
3. Empty `sans` for name-only queries → default to start / defining path.
4. `structure_and_plan` projection dropped family cards → include family/variation scopes.
5. Intent misses on “Can Black play…” / “is this a problem” → investigate regex widened narrowly.
6. Contract fixture count / version mismatch tests updated for v0.4.0.

No iterative overfitting beyond these engineering fixes.

---

## L. Computational measurements

### Deterministic `/v1/opening-context` (diagnostic set)

- Construction: typically **~1–5 ms** per call (`meta.timing_ms`)
- Prompt bytes: **~1.3–7.6 KB**
- LLM calls: **0**; Stockfish: **0**; Explorer: **0**

### Coach Path A (test)

- LLM calls: **0**; cost: **$0**

### Path B/C live synthesis

Not measured with a provider key in this run. Expected profile (by design, not claimed latency vs System D):

- B: 1 synthesis call, 0 engine skills
- C: ≤2 skill calls + verify/revision as today

Do **not** compare to System D’s 38.7 s average on a different corpus.

---

## M. Regression results

| Suite | Result |
| --- | --- |
| `services/chess-engine/tests` | **453 passed** (after fixture/version fixes) |
| `services/coach/tests` | **111 passed** |
| `packages/analysis-schema/tests` | **70 passed**, 35 skipped |
| Opening unit (7A/7B/7C) | All passed |

Non-opening tactical/strategic paths preserved when router returns `none`.

---

## N. Remaining conceptual limitations

- No live Path B/C answer corpus without API key in this checkpoint
- Family association still ~75%; obscure lines stay sparse
- Some open-game structure soft-matches can still appear on e4/e5 shells (approximate/related)
- No Explorer popularity evidence
- Concept library still draft status
- Player-aware depth uses existing memory only (no repertoire engine)

---

## O. Phase 7D integration requirements

1. Wire player model / repertoire preferences into recommendation projection without altering facts  
2. Optional Explorer adapter with bounds, labeling, caching  
3. Promote high-value concepts beyond `SOURCE_SUPPORTED_DRAFT` with real sources  
4. Live opening coaching measurement harness with provider cost/latency by path  
5. Targeted enrichment for high-traffic families still lacking cards  
6. Keep budgets and Path A/B/C separation as coach defaults

---

## P. Changed files, branch and commit

**Branch:** `jitarth/phase7c-opening-coach-integration`

Primary changes:

- `packages/analysis-schema/openapi.yaml` (+ example `34-opening-context-*.json`, mock, schema tools, README version)
- `services/chess-engine/.../handlers/opening_context.py`
- `services/chess-engine/.../openings/{service,prompt_context}.py`
- `services/coach/coach/{opening_intent,agent,tools,prompts,config,chess_client,investigation}.py`
- Tests under engine/coach; `eval/reports/phase7c_*.md`, `_phase7c_diagnostics.json`, `eval/framework/experiments/phase7c/`

**Commit:** `d5a2aeb606e2278d35626ea3d777afd5099fec44`

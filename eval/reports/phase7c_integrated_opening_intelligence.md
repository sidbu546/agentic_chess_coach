# Phase 7C — Integrated Opening Intelligence and Efficient Coaching

**Branch:** `jitarth/phase7c-opening-coach-integration`  
**Commit:** `d5a2aeb`  
**Base:** Phase 7B `jitarth/phase7b-opening-conceptual` (`5eaa866` / `6ce241a`)  
**Status:** Implementation checkpoint + final live functionality smoke (no Phase 7D; no formal eval restart; LLM unchanged; live LLM answers blocked by missing OpenRouter credentials)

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

**Enforced (not merely advisory):**

| Limit | Enforcement |
| --- | --- |
| Path A engine skills | Hard-blocked (`opening_skill_allowed` → false) |
| Path B engine skills | Hard-blocked when `opening_max_skill_calls=0` (default) |
| Path C skill calls | Cap `COACH_OPENING_MAX_SKILLS` (default **2**); gate returns budget error |
| Opening context fetches | Cap 1 per request (`opening_max_fetches`) |
| Tool-loop rounds | `min(max_tool_rounds, opening_max_tool_rounds)` for Path B (default 4) |
| Verify/revision | Existing Phase 6: max 1 revision |

**Advisory / server-side (unchanged Phase 6):** skill node/depth budgets live in chess-engine search policy; coach does not invent a second node ledger for openings.

**Escalation:** Hybrid soundness questions (`sound` / sacrifice / concrete break / “can … play”) route to **Path C** at intent time and reuse the same opening-context prefetch. Concept `needs_live_investigation` is **provisional caution** (uncertainty notes), not an automatic Stockfish mandate — escalating Path B on that flag alone would make ordinary teaching engine-heavy. Path B gate still permits an explicit `max_skill_calls > 0` grant if a future router sets it.

Explorer / historical statistics: **deferred** (`meta.explorer_deferred=true`).

---

## H. Verification and provenance

Existing `/v1/verify` remains for **mechanical** claims (legal moves, material, concrete engine lines when tools ran). Opening conceptual content stays `SOURCE_SUPPORTED_DRAFT`. The mechanical verifier does **not** certify opening-name correctness, ECO pedagogy, or plan quality. Distinctions preserved in prompt notes:

- Opening identity / ECO / defining sequences (catalog)
- Legal illustrative lines (replay-validated upstream)
- Current-position structure facts vs future typical structures
- Engine-supported claims only when Path C skills actually ran
- Conceptual interpretations remain provisional

---

## I. Obscure and unsupported openings

Fallback: identity + defining sequence (when resolved) + DVE-lite + general concepts + uncertainty. Latvian/Grob diagnostics show sparse cards without inventing family plans. ~25% catalog names without family association remain coverage gaps for future enrichment (not bulk essay generation).

---

## J. Representative coaching answers

Frozen questions: `eval/framework/experiments/phase7c/questions.json`  
Raw diagnostics: `eval/reports/_phase7c_diagnostics.json`  
Live smoke: `eval/reports/_phase7c_live_functionality.json` (harness `eval/framework/experiments/phase7c/run_live_functionality_check.py`)

### Path A (coach regression)

Coach test `test_opening_direct_lookup_zero_llm`: identity question → `llm_calls=0`, `model=deterministic-opening`, non-empty answer.

### Six targeted live functionality checks (final smoke)

| ID | Question theme | Path | Position / move validation | Concepts (post-fix) | Live LLM answer |
| --- | --- | --- | --- | --- | --- |
| live01 | Italian idea | B | Italian SAN path OK | quiet/sharp, Italian ideas, future center | **Blocked** — no API key |
| live02 | Dragon vs Accelerated | B | start OK | `var_dragon_vs_accel`, Sicilian ideas | **Blocked** |
| live03 | QGD Exchange / Carlsbad | B | Exchange SAN path OK | `var_qgd_exchange`, QGD ideas | **Blocked** |
| live04 | Latvian Gambit | B | start OK | sparse (`gen_development` only) | **Blocked** |
| live05 | French on Italian board | B | Italian-ish board OK; French requested | `fam_french_ideas` (board ≠ request) | **Blocked** |
| live06 | KG accept `...exf4` | C | `e4 e5 f4` OK; **`exf4` legal** | KG sharp + family ideas | **Blocked** |

Path match **6/6**. Context Stockfish searches **0/6**. Ordinary Path B packages do not call the engine.

**Provider configuration:** Existing OpenRouter reuse pattern is documented (`OPENAI_API_KEY=sk-or-v1-…`, `OPENAI_BASE_URL=https://openrouter.ai/api/v1`, frozen `~openai/gpt-luna-latest`). No `.env`, keychain item, or process env key is available in this agent environment — credentials are **genuinely unavailable**. Live Path B/C coaching text therefore could not be generated; cost fields are **not** reported as zero.

### Deterministic package excerpts (stand-ins, not LLM answers)

- **Italian:** distinctive quiet vs sharp + Italian ideas; future e4/e5 tension labeled future-typical.
- **Dragon vs Accel:** explicit `...d6` vs `...d5`-in-one / Maróczy trade-off card.
- **Carlsbad:** `var_qgd_exchange` future-typical Carlsbad path (exact `struct_carlsbad` not yet on board after bare Exchange — hard structure gate preserved).
- **Latvian:** identity C40 + defining `e4 e5 Nf3 f5`; no invented Latvian essay; prior false KG/Italian plan bleed removed.
- **French on Italian board:** French family concepts with divergence uncertainty.
- **KG sac:** Path C routing with KG tactical-character card; engine skills allowed ≤2.

Intent path match rate on frozen 16-q set: **16/16 (1.0)**.

---

## K. Diagnostic failures and corrections

During implementation:

1. Broad variation substrings falsely activated across families → tightened in 7B; 7C router avoids over-triggering move-review.
2. Requested-vs-board confusion → explicit dual fields + uncertainty note.
3. Empty `sans` for name-only queries → default to start / defining path.
4. `structure_and_plan` projection dropped family cards → include family/variation scopes.
5. Intent misses on “Can Black play…” / “is this a problem” → investigate regex widened narrowly.
6. Contract fixture count / version mismatch tests updated for v0.4.0.

### Live-check corrections (narrow)

7. Path B must not auto-escalate to Stockfish solely because concept cards set `needs_live_investigation` (would make ordinary teaching engine-heavy). Hybrid asks escalate via **Path C routing**; Path B gate still honors an explicit skill budget if granted.
8. Latvian question falsely activated King’s Gambit ideas via generic tag `gambit`, and Italian/Spanish future plans via soft e4/e5 structure without family agreement → tightened family/structure activation; removed bare `gambit` tag.
9. `gen_development_vs_greed` no longer sets `needs_live_investigation` (was polluting every package meta flag).
10. Carlsbad teaching without exact c3/d4 vs c6/d5 skeleton: activate `var_qgd_exchange` via specific tags; hard `struct_carlsbad_plans` gate unchanged.
11. Coach budget tests added for Path B block / Path B explicit budget / Path C hybrid routing.

No repeated optimization against the six smoke cases beyond these fixes.

---

## L. Computational measurements

### Deterministic `/v1/opening-context` (diagnostic + live smoke)

- Construction: typically **~2–8 ms** warm; first cold call ~1.2 s (library/graph load)
- Prompt bytes (six live cases): **~3.2–6.2 KB**
- LLM calls in context builder: **0**; Stockfish: **0**; Explorer: **0**

### Coach Path A (test)

- LLM calls: **0**; cost: **$0** (deterministic; no provider)

### Path B/C live synthesis

**Not executed** — `OPENAI_API_KEY` absent. Provider cost is **unknown / unavailable** (must not be reported as $0).

Design profile (not measured latency):

- B: 1 synthesis call, 0 engine skills
- C: ≤2 skill calls + verify/revision as today

Do **not** compare to System D’s 38.7 s average on a different corpus.

---

## M. Regression results

| Suite | Result |
| --- | --- |
| `services/chess-engine/tests` | **453 passed** |
| `services/coach/tests` | **116 passed** |
| Opening unit (7A/7B/7C) + budget tests | Passed |

Non-opening tactical/strategic paths preserved when router returns `none`.

---

## N. Remaining conceptual limitations

- **No live Path B/C coaching answers** in this environment (OpenRouter credentials unavailable)
- Exact Carlsbad structure card still requires c3/d4 vs c6/d5; bare Exchange uses future-typical variation card
- Family association still ~75%; obscure lines stay sparse
- No Explorer popularity evidence
- Concept library still draft status
- Player-aware depth uses existing memory only (no repertoire engine)
- Mechanical verifier does not prove conceptual opening explanations

---

## O. Phase 7D integration requirements

1. Wire player model / repertoire preferences into recommendation projection without altering facts  
2. Optional Explorer adapter with bounds, labeling, caching  
3. Promote high-value concepts beyond `SOURCE_SUPPORTED_DRAFT` with real sources  
4. Live opening coaching measurement harness with provider cost/latency by path (requires credentials)  
5. Targeted enrichment for high-traffic families still lacking cards  
6. Keep budgets and Path A/B/C separation as coach defaults

---

## P. Changed files, branch and commit

**Branch:** `jitarth/phase7c-opening-coach-integration`

Feature commit: `d5a2aeb`  
Report commit: `8bec72b`  
Live-check follow-up: see latest commit on this branch.

Primary live-check deltas:

- `services/coach/coach/{agent,investigation,tools,opening_intent}.py` — Path B/C budgets; no false Path B engine escalation
- `services/coach/tests/test_opening_budgets.py`
- `services/chess-engine/.../knowledge/{retrieve,library_v1}.py` — activation / flag corrections
- `eval/framework/experiments/phase7c/run_live_functionality_check.py`
- `eval/reports/_phase7c_live_functionality.json`, this report

---

## Q. Final live functionality check — verdict

| Item | Status |
| --- | --- |
| Provider config resolved for live LLM? | **No** — OpenRouter pattern known; credentials unavailable |
| Six live coaching answers completed? | **No** (0/6 LLM); **Yes** for position validation, routing, context packages (6/6) |
| Ordinary conceptual Path B invoke Stockfish? | **No** (0 searches in context; skills gated) |
| Path B→investigation escalation | Handled by **Path C intent routing** + bounded skill budget; not via draft `needs_live_investigation` auto-escalate |
| Narrow corrections shipped? | Yes (activation bleed, budget tests, report/harness) |
| Deferred cumulative eval / Phase 7D / model change? | **Not started** |

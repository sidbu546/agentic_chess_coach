# Phase 6D.3 — Strategic Reasoning and Positional Plan Investigation

**Branch:** `jitarth/phase6d3-strategic-reasoning`  
**Commit:** `79b5621`  
**Foundation:** Phase 6D.2 `424126a`  
**Constraint:** No FINAL_TEST learning/tuning; no extra agents; no weight updates; no eval redesign; no opening/endgame packs; no automatic feedback learning.

---

## A. Existing strategic capability audit

| Capability | Status before 6D.3 | Notes |
|---|---|---|
| Pawn structure (isolated / doubled / passed) | **Reliable Core** | `rules/structure.py` |
| Pawn islands / majorities / chains | **Partial → extended** | Islands + majority added; chain relationships remain light |
| Open / semi-open files | **Reliable Core** | `file_pawns` |
| Attacking / defending relationships | **Reliable Core** | relations / alignments |
| Weak squares / outposts | **Missing → candidate signal** | `candidate_outpost_squares` (not-pawn-attacked ≠ established outpost) |
| Piece mobility | **Reliable (6D.2)** | geometric vs legal; not “higher = better” |
| Development | **Observable only** | `undeveloped_minors` on home squares |
| King safety | **Incomplete** | No numeric safety eval; exposure only via relationships/checks |
| Material imbalances | **Reliable** | inventory + imbalance_summary |
| Piece exchanges / relationship diffs | **Reliable (6D.2)** | `relationship_diff` (+ structure before/after) |
| Engine candidates / compare | **Reliable** | analyze / compare / ReviewMove |
| Threat / Tactical Mechanism | **Reliable (6D.1/6D.2)** | compose under SharedBudget |
| Shared budgets / search provenance | **Reliable (6D.2)** | reused |

**Minimum additions:** structure snapshot + islands/majority/outpost candidates/undeveloped minors; one Strategic Reasoning skill; coach toggle; 4 advisory Knowledge records (K016–K019).

---

## B. Strategic reasoning semantics

| Term | Meaning |
|---|---|
| Positional fact | Mechanically established board feature (e.g. open file, isolated pawn) |
| Strategic interpretation | Conditional reading of why a fact may matter |
| Strategic opportunity | Objective that deserves investigation |
| Strategic plan | Conditional objective + candidate moves + preconditions + opponent resources + risks |
| Engine-supported viability | Search evidence of reasonable soundness in budget scope |
| Strategic explanation | Evidence-supported account tied to the player’s question |

**Not conflated:** feature presence ≠ importance; engine preference ≠ unique plan; feature diff after a move ≠ causality.

Evidence levels: `positional_fact` → `strategic_interpretation` → `opportunity_proposed` → `plan_proposed` → `engine_supported_viability` → `supported_in_scope` / `refuted` / `unresolved`.

---

## C. Skill architecture and contract

| Layer | Artifact |
|---|---|
| Skill | `skills/strategic_reasoning.py` |
| HTTP | `POST /v1/analyze-strategy` |
| Schema | `AnalyzeStrategyRequest` / `AnalyzeStrategyResponse` (v0.3.0 additive) |
| Coach | `analyze_strategy` tool; `COACH_STRATEGIC_REASONING` / `Settings.strategic_reasoning_enabled` |

**Objectives:** `assess_opportunities`, `investigate_plan`, `explain_quiet_move`, `compare_alternatives`, `investigate_piece_improvement`, `investigate_pawn_break`, `investigate_exchange`.

**Outputs:** structured opportunities/plans with facts, structural diffs, engine viability, optional tactical screens — not coaching prose.

---

## D. Reused and new positional primitives

| Primitive | Status |
|---|---|
| Isolated / doubled / passed pawns, open files | Existing |
| `pawn_islands`, `pawn_majority`, `structure_snapshot` | **New / extended** |
| `candidate_outpost_squares`, `undeveloped_minors` | **New** (documented limitations) |
| Mobility + relationship_diff | Reused (6D.2); structure before/after attached |
| SharedBudget + threat screen composition | Reused |

No Stockfish-eval recreation.

---

## E. Implemented strategic investigation procedures

| Procedure | Coverage |
|---|---|
| A. Pawn-structure opportunities | Isolani / passed / majority facts → opportunities; breaks via `investigate_pawn_break` |
| B. Piece improvement | Restricted mobility sample + destination investigation; competing “duty” interpretation |
| C. Open-file / outpost | File occupation candidates + entry squares; outpost candidates with caveats |
| D. Pawn breaks | Legal break candidates; structure/relationship diffs; tactical screen |
| E. Development / exposure | Undeveloped-minor facts; no numeric king-safety score |
| F. Exchanges / practical compare | `compare_alternatives` with dual diffs + engine compare; trade-off note |

`forcedness_claim` is always `"none"`.

---

## F. Conditional plan representation

Plans include: strategic objective, hypothesis, positional facts, candidate first moves, preconditions, opponent resources, structural changes, engine viability, tactical screen, competing interpretations, limitations. Continuations are illustrative — not forced opponent replies. Multiple viable plans allowed; unresolved is valid.

---

## G. Knowledge and Policy integration

- Added advisory records **K016–K019** (open file; pawn break; piece improvement vs duty; isolani dual). Library size 15 → 19. Independent principles; not FINAL_TEST-derived.
- Policy/prompt: invoke `analyze_strategy` for plans / quiet positional questions when evidence insufficient — **not** merely because ReviewMove returned GRADUAL/NONE.
- Investigation state counts `analyze_strategy`.
- Teaching guidance: position-specific plans, trade-offs, opponent resources, uncertainty; no feature dumps or maxims.

---

## H. Contrastive investigation

Reuses discovery + restricted MultiPV compare, `relationship_diff`, and optional threat screening. Competing interpretations are attached explicitly (e.g. activity vs isolani weakness).

---

## I. Evidence semantics and provenance

- Deterministic facts vs interpretations vs engine viability are separate fields.
- `supported_in_scope` requires near-best viability under budget + non-snapshot linked facts + no non-pawn hang — not knowledge retrieval or feature presence alone.
- Hanging pawns after tension/breaks are **not** automatic refutations.
- Clearly worse candidates (eval gap) → `unresolved` / `refuted`, not supported.
- Searches charged to shared budget appear in `searches`.

---

## J. Cross-skill composition and shared budgets

| Limit | Value |
|---|---|
| Nodes | 80_000 (`strategic_reasoning`) |
| Max engine calls | 10 (shared with nested threat screens) |
| Max candidates / defenses / hypotheses | 4 / 3 / 4 |

No recursive HTTP. Nested threat investigation does not reset budget. Threat/Tactics not auto-run for every strategic call — selective screen only.

Bounded corrections: opportunity diversification (avoid open-file flooding); conservative support promotion; non-pawn hang for refute.

Preserved known limitations: bounded defenses; incomplete opponent-threat inference; experimental overload; incomplete semantic verification; incomplete cost metering.

---

## K. Diagnostic suite and reference validation

Locked cases: `eval/framework/experiments/phase6d3/diagnostic_cases.json` (**15**).  
FEN/move legality validated with python-chess.  
Skill results: **15/15 passed** (`skill_diagnostic_results.json`). Avg ~1.4 engine calls/case; ~0.07s/case in this run.

Coverage includes: useful open file; open file with contest limits; piece improvement; defensive-duty restriction; viable vs failing pawn break; isolani target vs activity compensation; outpost vs fake outpost; development lead; premature aggression; exchange compare; near-equal e4/d4; quiet multi-plan.

---

## L. Live-agent comparison

Toggle: `strategic_reasoning_enabled` off (6D.2-like) vs on (6D.3). Threat Analysis + Tactical Mechanism + Knowledge on for both.

Artifacts: `eval/framework/experiments/phase6d3/live_agent_compare.json` + arm jsonl files.

| Metric | Value |
|---|---|
| Cases | 10 |
| `analyze_strategy` used (6D.3) | **8 / 10** |
| Appropriately unused | `d3_open_file_no_entry` (tactical Rxh8+ path); `d3_exchange` (review_move / explore_line) |
| Mean latency 6D.2-like | ~18.9s |
| Mean latency 6D.3 | ~21.1s |

Examples:

- **Supported strategic opportunity:** open h-file / isolani / piece improvement — 6D.3 routes through `analyze_strategy` then verifies with explore/review.
- **Rejected premature aggression:** Qh5 — both arms prefer d4; 6D.3 also calls strategy after threat/review.
- **Multiple viable plans:** e4 vs d4 and quiet Italian — strategy invoked; no unique-plan overclaim.
- **Strategy unnecessary:** open-file question answered by hanging rook tactic without strategy; Bxf7 exchange declined via review_move.
- **Note on `d3_pawn_break_fail`:** shallow/engine evidence treated `...f5` as playable in this constructed Italian-with-Qf3 setup; both arms said roughly equal. Skill diagnostics still avoid `supported_in_scope` auto-promotion for inferior plans; case remains a useful caution that “tempting break” negatives need sharper tactical FENs for live coaching contrast.

No manufactured human scores. Cost metering may still show `0.0` — not treated as free inference.

---

## M. Computational overhead

Skill diagnostics remain cheap (~1.4 engine calls/case). Live latency depends on tool stacking when strategy + threats/tactics fire. Cost fields may still show incomplete metering.

---

## N. Remaining strategic limitations

- No full king-safety model or space evaluation.
- Outposts are candidate signals only; establishability not fully proven.
- Long maneuver sequences unsupported unless short candidates + engine viability exist.
- Opponent plan inference remains incomplete.
- `supported_in_scope` is scoped — not mathematical proof of unique best plan.
- Human-rated coaching lift not established in this phase.

---

## O. Proposed cumulative Phase 6 evaluation

Compare **frozen pre-Phase-6 System C** vs **integrated Phase 6D.3 agent** on a **fresh independent** case set (not FINAL_TEST holdout reuse).

Suggested compact battery (~24–36 cases):

1. Move review (BEST / EQUAL / CONCRETE / GRADUAL licenses)
2. Threat understanding
3. Tactical mechanism explanation
4. Quiet positional decisions
5. Strategic plan generation
6. Near-equal practical comparisons

**Method:** existing eval framework + blind UI; same model/provider/engine/knowledge toggles controlled; record tools, evidence, answers, cost/latency.

**Handling incomplete cross-version history:** do **not** require a separate live eval for every intermediate commit (6A→6B→6C→6D.1→6D.2). Prefer:

- One cumulative System C vs 6D.3 comparison on fresh cases;
- Optional ablation toggles within the 6D.3 codebase (Knowledge / Threat / Tactics / Strategy off) when attribution of lift is needed;
- Preserve prior phase reports as milestone documentation, not as substitute holdouts.

Do **not** implement the full cumulative evaluation in this task.

---

## P. Phase 6E feedback-driven improvement recommendations

- Blind-rate live 6D.2 vs 6D.3 strategic answers; mine failure modes (feature spam, overclaiming support, missed duties).
- Tighten plan↔evidence linkage teaching without adding agents.
- Consider bounded opponent-plan hypotheses only where Core facts support them.
- Defer opening/endgame packs until cumulative eval shows strategic gap concentration.
- Do not auto-learn from FINAL_TEST Ideal Reasoning.

---

## Q. Changed files, branch and commit

**Branch:** `jitarth/phase6d3-strategic-reasoning`  
**Commit:** `79b5621`

Primary paths:

- `services/chess-engine/chess_service/skills/strategic_reasoning.py`
- `services/chess-engine/chess_service/handlers/strategic_reasoning.py`
- `services/chess-engine/chess_service/rules/structure.py` (extensions)
- `services/chess-engine/chess_service/api/app.py`, `engine/budgets.py`
- `packages/analysis-schema/openapi.yaml`, mock, example `33-analyze-strategy-open-file.json`
- `services/coach/coach/{tools,config,agent,chess_client,investigation,prompts}.py`
- `services/coach/coach/knowledge/library_v1.json` (K016–K019)
- `eval/framework/experiments/phase6d3/*`
- this report

---

### Representative traces

| Outcome | Pointer |
|---|---|
| Supported / viable open-file plan | skill + live `d3_open_file_useful` (6D.3 used `analyze_strategy`) |
| Rejected premature aggression | skill + live `d3_dev_aggression_unsound` |
| Inferior / screened break | skill `d3_pawn_break_fail` (not auto-supported); live both arms still call it playable — FEN limitation noted |
| Multiple viable plans | live `d3_near_equal`, `d3_quiet_multiplan` |
| Appropriately unresolved / qualified | isolani dual; quiet multi-plan |
| Strategy unnecessary | live `d3_open_file_no_entry` (Rxh8+); `d3_exchange` (review_move) |

---

*Phase 6D.3 gives the coach an investigation capability for positional opportunities and conditional plans — not a static feature report disguised as strategy.*

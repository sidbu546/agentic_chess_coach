# Phase 8D — Complex Endgame Intelligence, Conversion and Transitions

**Branch:** `jitarth/phase8d-complex-endgames-transitions`  
**Base:** Phase 8C `de67687` / feature `4683715`  
**Contract:** analysis-schema **v0.7.0** (additive `POST /v1/analyze-endgame`)  
**Date:** 2026-12-08  

Stopping point: final substantive Endgame Intelligence milestone complete. Phase 9 **not** started.

---

## A. Architecture and existing capability reuse

Thin **Endgame Investigation Skill** (`skills/endgame_investigation.py`) composes:

| Capability | Reuse |
| --- | --- |
| Core / recognition | `recognize_endgame`, `recognize_patterns`, geometry primitives |
| Phase 8B techniques | `assess_technique_progress` (deepened Lucena/Philidor predicates) |
| Phase 8A tablebase | nested `probe_position_outcome` / `build_tablebase_probe_response` under `ProbeBudget` |
| Phase 6 | optional nested `analyze_strategy` for exchange/transition; relationship diffs; SharedBudget Stockfish |
| Phase 8C coach paths | Path D escalation; tool `analyze_endgame`; evidence precedence on ReviewMove |

No new chess engine, Stockfish pool, autonomous LLM agent, parallel strategy subsystem, separate verifier, or universal conversion score.

Principle preserved: **LLM controls investigation goals; Core/engine/TB supply chess truth.**

---

## B. Tablebase and engine evidence precedence

`coach/evidence_precedence.py` attaches `evidence_channels` + `precedence` to ReviewMove after the TB overlay:

1. **Theoretical outcome** (TB when available) precedes engine cp narration for compatible WDL propositions.
2. **Actual-game / clock** caveats remain distinct (cursed/blessed ≠ automatic result).
3. **Engine move quality** stays a separate channel (verdict / license unchanged).
4. **Technique alignment** and **pedagogy** remain separate.

Guidance covers TB draws vs engine “winning” language, outcome-worsening moves preferred by shallow search, and same-WDL peers that still differ in DTZ/teaching value. No silent WDL→cp mapping. Behavior unchanged when TB unavailable.

---

## C. Endgame Investigation Skill

Endpoint: `POST /v1/analyze-endgame` (contract v0.7.0).

Objectives (coherent vocabulary, not one skill per concept):

- `assess_conversion`, `investigate_conversion_plan`, `compare_conversion_plans`
- `investigate_defensive_resources`, `investigate_drawing_mechanism`
- `evaluate_exchange`, `compare_liquidation`, `investigate_transition`
- `resolve_technique_milestone`, `explain_endgame_decision`
- `investigate_fortress_hypothesis`

SharedBudget name `endgame_investigation` (80k nodes, ≤10 engine calls). Evidence levels: supported_in_scope / refuted / unresolved (+ positional/strategic labels). Engine approval ≠ strategic mechanism proof.

---

## D. Conversion hypothesis generation

Board-fact driven selection (≤ `max_hypotheses`): king activity, advance/create passer, rook activity, technical ending, restrain enemy passer. Each hypothesis carries relationships, concepts, preconditions, consequences, opponent resources, disconfirming observations, and status. Not every conceivable objective is emitted.

---

## E. Competing conversion plans

`compare_conversion_plans` investigates contrastive candidate maneuvers under the shared budget. Competing-objectives note: multiple viable approaches may exist; no unique-plan claim without distinguishing evidence; **no universal weighted endgame score**.

---

## F. Defensive resource investigation

Classifies resources as mechanically available / candidate practical / engine-supported / tablebase-supported / sampled. Explicit distinctions: available check ≠ saving resource; sampled ≠ exhaustive; TB results bound to probed FEN/history.

---

## G. Fortress and blockade limitations

Fortress is an **investigation hypothesis**, never an unconditional classifier. Terminology: suspected fortress / fortress-like / no breakthrough within scope. Flat eval and failed breakthrough samples do not prove a fortress; shallow search alone does not claim a theoretical draw.

---

## H. Endgame transition and liquidation analysis

Separates current position vs proposed resulting position vs alternatives. Records whether opponent can decline recapture. Tablebase on a descendant is **not** transferred to the root through an unproven sequence (`transition_guaranteed: false`). Nested strategy excerpt documents separate-budget gap for Phase 9.

---

## I. Advanced technique resolution

Deepened deterministic predicates (no longer `unknown` stubs):

- Lucena: `luc_shelter` (bridge-rank / check-lane geometry), `luc_coordinate` (king near pawn + rook mobility sample)
- Philidor: `phi_checks` (sampled legal checks / rear-check geometry)

Wrong-bishop, opposition, race geometry helpers remain geometric evidence — not outcome proofs. New Core helpers: `checking_distance`, `promotion_race_tempi`, `rook_checking_lanes`.

---

## J. Shared budgets and evidence reuse

- Skill charges one SharedBudget for its Stockfish searches.
- Nested TB uses ProbeBudget (does not reset coach-level TB probe counts; coach still accounts tool probes separately).
- Root TB reused when eligible; child probes avoided when root move lists suffice.
- **Gap (Phase 9):** nested `analyze_strategy` still creates its own SharedBudget — invocation is recorded, but nodes are not globally unified end-to-end. Documented in response `nested_budget_note`.

---

## K. Coach integration and verification

- Tool `analyze_endgame` gated like other engine skills; disabled with endgame context when feature off.
- Path D orchestration hint: call only for complex conversion/defense/fortress/transition — **not** every endgame.
- Intent router: `COMPLEX_INVESTIGATION` → Path D before generic teaching when investigation signals present.
- Ordinary conceptual/factual questions remain inexpensive.
- Existing verification claim types reused; no new verifier.

---

## L. Worked diagnostic cases

Frozen 16 cases in `services/chess-engine/scripts/phase8d_diagnostics.py` → `eval/reports/phase8d_diagnostics.json`.

All 16 deterministic investigations succeeded. Coverage includes conversion outside TB, competing plans, Lucena/Philidor/wrong-bishop milestones, defense, fortress hypotheses, exchanges, and declineable liquidation.

Negative controls covered in unit tests: active king ≠ sound; fortress not proved by flat eval; check ≠ draw; sampled liquidation not forced; no fabricated TB outside coverage.

---

## M. Actual computational measurements

From `phase8d_diagnostics.json` (deterministic only; **no live LLM**):

| Metric | Value |
| --- | --- |
| Cases | 16/16 ok |
| Total wall | ~600 ms |
| Latency min / median / max | 0 / 32 / 150 ms |
| Engine calls per case | 0–2 |
| Nodes used (conversion cases) | ~160k under SharedBudget |
| LLM teaching quality | **unvalidated** (no authorized OpenRouter credentials used) |

Scripted/mocked synthesis: N/A for this skill path beyond unit tests. Do not claim end-to-end coaching efficiency from mocked model responses.

---

## N. Regression results

| Suite | Result |
| --- | --- |
| chess-engine `pytest tests/` | **533 passed**, 1 fixed inventory assert (37 fixtures); re-run clean after differential count bump |
| coach `pytest tests/` | **142 passed** |
| analysis-schema `pytest tests/` | **76 passed**, 38 skipped (no live server) |
| New skill tests | 15 passed |
| Precedence + intent tests | 18 passed |

Existing behavior preserved when investigation irrelevant/disabled. Frozen evaluation artifacts and teammate-owned player-model trees were not modified for this milestone (unrelated dirty `eval/` trees left uncommitted).

---

## O. Remaining analytical and live-validation limitations

- Live LLM teaching quality unvalidated (OpenRouter credentials unavailable / not reused).
- Nested strategy budget not globally charged into endgame SharedBudget.
- Fortress remains hypothesis-only outside TB.
- Technique predicates are geometric/sampled — not exhaustive theoretical solvers.
- No exhaustive corresponding-squares / complete rook-ending theory.
- Remote TB depends on environment configuration (same as 8A/8B).

---

## P. Phase 9 integration readiness

Interfaces ready for consumption (do **not** implement full-game review in 8D):

- `/v1/analyze-endgame` evidence packages (hypotheses, plans, defense, fortress, transition)
- Precedence channels on ReviewMove for outcome vs quality vs pedagogy
- Technique milestone progress for learning opportunities
- Diagnostics JSON as a pattern for selective instructive-moment investigation

Approved Phase 9 direction (documented only):

- **9A** Efficient full-game analysis infrastructure + shared evidence store  
- **9B** Deterministic Game Review  
- **9C** AI Game Explanations  
- **9D** Professional UI (En Croissant inspiration subject to GPL-3.0 — **not inspected in 8D**)

---

## Q. Changed files, branch and commit

**Branch:** `jitarth/phase8d-complex-endgames-transitions`

Primary additions/changes:

- `packages/analysis-schema/openapi.yaml` → v0.7.0 + AnalyzeEndgame schemas; examples/types/mock
- `services/chess-engine/.../skills/endgame_investigation.py` + handler + route
- `services/chess-engine/.../endgames/knowledge/progress.py` (Lucena/Philidor deepen)
- `services/chess-engine/.../endgames/recognition/geometry.py` (race/check helpers)
- `services/coach/coach/evidence_precedence.py` + tools/agent/intent/prompts wiring
- Tests + `scripts/phase8d_diagnostics.py` + this report + `phase8d_diagnostics.json`

**Feature commit:** `a60bc5d`  
**Report commit:** _(this file records the feature hash; follow-up may pin itself)_

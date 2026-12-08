# Phase 8B — Endgame Conceptual and Technique Intelligence

**Branch:** `jitarth/phase8b-endgame-conceptual-technique`  
**Base:** Phase 8A checkpoint `f97648b` (feature `b4f0162`)  
**Contract:** analysis-schema **v0.6.0** (additive `POST /v1/endgame-context`)  
**Date:** 2026-12-08  

Stopping point: validated implementation checkpoint. Phase 8C coach routing **not** started.

---

## A. Phase 8A real-provider validation and corrections

### Real providers exercised

| Provider | Availability | Notes |
| --- | --- | --- |
| Local Syzygy (`CHESS_SYZYGY_PATH`) | **Not configured** on this machine | No tables downloaded; binaries not committed |
| Remote Lichess (`CHESS_TABLEBASE_REMOTE=1`) | **Available** | Live HTTP probes succeeded |

### Measured remote probes (actual, not simulated)

| Position | FEN (abbrev.) | WDL | DTZ | Latency | Notes |
| --- | --- | --- | --- | --- | --- |
| KQK | `4k3/…/7Q w` | **+2** | 9 | ~361 ms | Win for STM |
| KRK | `4k3/…/R7 w` | **+2** | 17 | ~340 ms | Win for STM |
| KPK opposition-like | `…/4k3/…/4K3/4P3 w` | **0** | 0 | ~405 ms | Draw — intuition is not source of truth |
| KQ near corner | `7k/…/6Q1/4K3 w` | **+2** | — | ~0.4–1.3 s with moves | 25 preserve / **3 worsen** (`Qg6`,`Qg7+`,`Qg8+` → draw/stalemate themes) |

Child perspective: provider WDL is side-to-move; root-player comparison uses negation. Clock field keeps `actual_clock_interpretation: unresolved`.

### Phase 8A semantic audit (consumed carefully in 8B)

| Topic | Handling |
| --- | --- |
| WDL perspective | STM; documented on probes and candidate assessments |
| Child conversion | Negate child WDL for mover comparison |
| Fresh-counter vs actual-clock | Left **explicitly unresolved** in thin probes and context uncertainty |
| Cursed/blessed | Normalized via existing `claim_license` / notes; not treated as unconditional wins |
| Move-set completeness | Incomplete coverage cannot establish uniqueness (8A licenses preserved) |
| Shared probe budgets | `assess_candidates` / `probe_position_outcome` **reuse** caller `ProbeBudget` (no silent reset) |
| Outcome vs geometry | Mechanical milestone progress kept separate from WDL preservation |

**Correction added:** `probe_position_outcome(board, budget)` for nested technique comparisons without resetting budgets.

---

## B. Recognition architecture

Package: `chess_service/endgames/recognition/`

- Material signatures (absolute + relative attacker/defender keys)
- Role assignment (color-invariant)
- Geometry: opposition, square rule, key squares (simplified), passed/connected pawns, rook cutoff candidates, edge/corner metrics, wrong-bishop rook-pawn
- Aggregate `RecognitionBundle` with explicit limitations

Docs: `recognition/RECOGNIZERS.md`.

Recognition alone never implies a theoretical outcome.

---

## C. Theoretical pattern recognition

`patterns.py` match tiers:

1. `exact_canonical` — curated FEN match  
2. `verified_pattern` — hard predicates  
3. `related_geometry` — incomplete preconditions  
4. `suspected_applicability` — weak heuristic  
5. `no_match`

Lucena/Philidor require more than `KRPvKR`. Tablebase WDL does not promote a named pattern claim.

---

## D. Technique knowledge representation

`endgames/knowledge/schema.py` — lightweight `EndgameTechnique` + `SubgoalSpec` (conditional-knowledge style; not a heavy ontology).

Fields cover id, explanation, category, applicability band, material/pattern gates, subgoals, maneuvers, defensive resources, provenance, validation status, version.

---

## E. Initial conceptual coverage

Library stats (v1):

| Metric | Count |
| --- | --- |
| Techniques | **28** |
| Tier 1 | 14 |
| Tier 2 | 11 |
| Tier 3 (hypothesis) | 3 |
| Deterministic progress predicates | **8** |

Tier 1 includes KQ/KR/KBB/KBN mates, opposition, key squares, outflanking, square rule, reserve tempi, pawn races, Lucena, Philidor, wrong bishop, rook cutoff. Tier 2/3 as specified (Vancura, triangulation, fortresses, …) with appropriately limited claims.

---

## F. Technique subgoals and progress predicates

Statuses: `achieved` | `pending` | `blocked` | `not_applicable` | `unknown`, with board evidence.

Deep predicates for: `kq_mate`, `kr_mate`, `opposition`, `key_squares`, `square_rule`, `lucena`, `philidor`, `wrong_bishop_rook_pawn`.

No universal weighted progress score. Mobility reduction ≠ permanent restriction; proximity ≠ conversion.

---

## G. Candidate maneuver assessment

`maneuvers.py`: bounded legal generators (rook cutoff, king approach, third-rank, checks, pawn advances). Scope disclosed as non-exhaustive.

Assessment kinds separate win-preserved+milestone / other path / no milestone / worsened despite geometry / outcome unavailable.

DTZ/DTM not used as pedagogical rank.

---

## H. Defensive resources

Each substantive technique lists defensive resources (checks, stalemate, corner hold, blockade, …). Geometry ≠ proven effectiveness; samples ≠ exhaustive defense search. Interfaces ready for 8C/8D bounded investigation.

---

## I. Outcome-preservation integration

Optional via shared `ProbeBudget` + `probe_position_outcome`. Context projections that are purely conceptual (`general_technique`, `named_theoretical`, `material_factual`) **do not** call tablebases.

---

## J. Applicability and retrieval

`retrieve.py` distinguishes general explanation, canonical reference, current-board applicable, future/related investigation, requested-by-name.

Hard predicates remain hard. Question tags never force Lucena (etc.) on an unrelated board; “teach me Lucena” still returns a general explanation (Phase 7C-style separation).

---

## K. Illustrative positions and trajectories

- **21** curated legal positions (`positions.py`) with kinds: canonical, teaching, milestones, negative controls, STM/color contrasts, non-endgame control  
- Short trajectories with labels (`illustrative_teaching`, …); legal replay validated  
- Outcomes not hardcoded from intuition; `pos_opp_insufficient` records **actual** Lichess WDL=0  

---

## L. Knowledge provenance and validation

Record-level provenance types: mechanically_validated, source_supported, established_conceptual, llm_assisted_draft, independently_checked_example, expert_reviewed.

No fabricated citations; no claimed human review that did not occur. Mechanical legality / WDL agreement does not prove explanation correctness.

---

## M. Endgame context projections

`POST /v1/endgame-context` → rich `package` + compact `prompt_context` + `prompt_text`.

Projections: `material_factual`, `general_technique`, `named_theoretical`, `position_technique`, `outcome_inquiry`, `candidate_comparison`, `defensive_technique`, `endgame_transition`.

Zero mandatory LLM; zero Stockfish for ordinary conceptual paths.

---

## N. Worked examples and negative controls

Diagnostics: `eval/framework/experiments/phase8b/run_diagnostics.py` → `diagnostics_output.json` (**20** cases, ~12 ms total deterministic).

Coverage includes KQK, KRK open/partial, KBB, opposition win-fight vs insufficient draw geometry, key squares, pawn race/breakthrough sketches, Lucena + Lucena-fail, Philidor + fail, wrong-bishop hold vs cutoff, candidates, complex multi-piece, teach-on-unrelated-board, non-endgame control, color-reversed KQK.

Negative controls: Lucena-like without preconditions; Philidor without third rank; starting position must not get verified Lucena/Philidor.

---

## O. Actual computational measurements

| Metric | Value |
| --- | --- |
| Knowledge library size | 28 techniques |
| Recognizers / pattern assessors | ~10 geometry + pattern suite |
| Techniques with deterministic progress | 8 |
| Diagnostics total (20 cases) | ~12.4 ms |
| Typical recognition / progress / context | sub-millisecond to a few ms (CPU) |
| Serialized compact context | smaller than rich package (asserted in tests) |
| Remote TB latency (when enabled) | ~340–405 ms first probe; cache thereafter |
| Mandatory LLM calls | **0** |
| Mandatory Stockfish | **0** |

Local Syzygy disk access: N/A (not installed).

---

## P. Regression results

| Suite | Result |
| --- | --- |
| `tests/endgames/` (8A+8B) | **59 passed** |
| `tests/api/test_contract_fixtures.py` + `test_http.py` + openings | **269 passed** (with related API/openings batch) |
| `tests/skills/` + edge cases | **113 passed** |
| Contract bump | fixtures → 36 examples; schema **0.6.0** |

Opening intelligence, ReviewMove, analytical skills, and tablebase-probe fixtures remain green. Feature flags / frozen eval artifacts untouched.

---

## Q. Remaining limitations

- No local Syzygy tables in this environment (remote-only real validation)
- Key-square tables are simplified; corresponding squares not computed
- Lucena bridge / Philidor checking resources partially `unknown` pending 8C investigation
- Candidate generators are bounded samples, not forced/exhaustive
- No complete coach synthesis or ReviewMove tablebase-aware explanations yet (8C)
- Some Tier-2/3 entries are conceptual / hypothesis-oriented only

---

## R. Phase 8C integration readiness

Coach should consume `endgame_context` projections as **policy variants**, not new agents:

| Need | Projection / field |
| --- | --- |
| Factual material ID | `material_factual` |
| Teach a technique by name | `general_technique` / `named_theoretical` |
| Position-specific plan | `position_technique` + `milestones` |
| Exact outcome when eligible | `outcome_inquiry` + optional TB |
| Compare moves | `candidate_comparison` (shared budget) |
| Defense | `defensive_technique` |

Selection among direct factual / conceptual / tablebase-supported / engine-assisted investigation should remain the shared coach policy (Paths A–D style), with uncertainty and provenance preserved. Tablebase-aware ReviewMove can attach outcome-preservation + milestone evidence without a parallel reasoner.

**Not implemented in 8B:** live coach routing, synthesis prompts, Stockfish selective investigation wiring.

---

## S. Changed files, branch and commit

**Branch:** `jitarth/phase8b-endgame-conceptual-technique`

Primary additions:

- `services/chess-engine/chess_service/endgames/recognition/**`
- `services/chess-engine/chess_service/endgames/knowledge/**`
- `services/chess-engine/chess_service/endgames/conceptual_context.py`
- `services/chess-engine/chess_service/endgames/context_service.py`
- `services/chess-engine/chess_service/handlers/endgame_context.py`
- `services/chess-engine/tests/endgames/test_phase8b_endgame_intelligence.py`
- `packages/analysis-schema/openapi.yaml` (+ example `36-endgame-context-kqk.json`, mock, types)
- `eval/framework/experiments/phase8b/*`
- `eval/reports/phase8b_endgame_conceptual_and_technique_intelligence.md`

**Commit:** `8f44d14` — Add Phase 8B endgame conceptual and technique intelligence.

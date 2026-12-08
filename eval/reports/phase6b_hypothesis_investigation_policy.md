# Phase 6B — Hypothesis-Driven Investigation, Orchestration and Teaching Policy

**Branch:** `jitarth/phase6b-hypothesis-investigation-policy`  
**Base:** Phase 6A `05a37d7`  
**Foundation:** System C + Phase 6A material verification  
**Constraint:** No FINAL_TEST training/hill-climbing; no Phase 6C knowledge library; no multi-agent rewrite.

---

## A. Phase 6A material-summary correctness check

**Finding: implementation error** (also reflected as a reporting error in the Phase 6A write-up).

After `Rh8+ Ke7 Rxa8` on DEV L003:

| | Value |
|---|---|
| Inventory | White: rook + pawn; Black: two pawns |
| Count deltas (W−B) | rook **+1**, pawn **−1** |
| Nominal balance | **+400 cp** |
| Buggy summary (6A) | “White is up a rook and a pawn” |
| Correct summary | **“White is up a rook but a pawn down”** |

`imbalance_summary` only listed positive deltas for the ahead side, so a pawn deficit was mislabeled as an extra pawn up. Fixed in Core + `chessref` parity. Regression: `test_imbalance_summary_rook_up_pawn_down_not_rook_and_pawn_up`.

**Numeric claim ≠ prose:** `material_balance` with `balance_cp=400` can be supported while “four pawns up” prose is still refuted by the Phase 6A postcheck. Checked text now follows the corrected inventory summary.

---

## B. Audit of existing chess investigation capabilities

| Capability | Source | Nature |
|---|---|---|
| Pins, hanging, checks, x-rays, open/semi-open files | `/v1/position` facts → `position_brief` | Deterministic Core |
| Material inventory / balance | position + verify | Deterministic |
| Best moves / multipv | `analyze_position` | Engine |
| Candidate gaps / differences | `compare_moves` | Engine + structured diffs |
| Line legality + resulting facts | `explore_line` | Rules + optional analyze |
| Verdict + explanation license | `review_move` | Engine skill + frozen policy |
| Last-move / game patterns | `review_last_move`, `review_game` | Rules (+ engine loss) |

**Underutilized:** relationship facts were in context but not used as explicit investigation triggers; licenses were read as “stop explaining” rather than “don’t invent unsupported causality.”

**Missing (not built in 6B):** trapped-piece / mobility primitive; threat enumeration skill; opening/endgame packs; automatic opponent-reply soundness skill.

---

## C. Confirmed limitations of existing tools and policy (pre-6B)

1. BEST/EFFECTIVELY_EQUAL + NONE suppressed useful teaching/investigation.
2. Duplicate `review_move` / analyze stacks on the same candidates.
3. No operational hypothesis object separating relationship → mechanism → evidence.
4. Featured opponent replies could be speculative (DEV L006).
5. Teaching often skipped relationship-first framing (L005) or invented maxims (L007).

---

## D. Implemented hypothesis-investigation mechanism

**Module:** `services/coach/coach/investigation.py`

- `InvestigationState` (per request): cached reviews, tool counts, concise `HypothesisRecord`s (mechanism, status, evidence refs) — **not** private CoT.
- `inspect_relationships` tool: composes existing `/v1/position` facts (optional `after` line, `focus_squares`, optional hypothesis string for audit).
- Explicit caution: relationships ≠ proof of benefit.
- Prompt guidance for engine-guided vs relationship-guided paths; both remain LLM-controlled.

No extra mandatory LLM call; no second agent; no large ontology.

---

## E. Orchestration and evidence-sufficiency changes

- Move-review hint in user context when the question matches review patterns.
- `review_move` cache by UCI within the request (`reused` + orchestration note).
- `investigation_hints` from `sufficiency_checklist(verdict, mode, question)` attached to review results.
- License text differentiated for BEST vs EFFECTIVELY_EQUAL under NONE; GRADUAL allows bounded mechanism search without inventing tactics.
- Soft notes when re-analyzing after reviews already exist.
- Prefer one review per candidate; continue with relationships/lines when “why” remains unanswered.

Stockfish budgets unchanged.

---

## F. Teaching-policy changes

Prompt blocks (patterns, not rigid templates) covering DEV L001–L002, L004–L007:

- Practical differences when EFFECTIVELY_EQUAL without fake superiority.
- Relationship-before-move when it clarifies tactics.
- Local lessons only when useful; no false universal maxims.
- Ordinary chess language; raw eval only if requested/preferences.
- Negative control: do not dump unrelated fact-list concepts.

---

## G. Architectural layer assignments

| Change | Layer |
|---|---|
| Material summary up/down deltas | **Core** (6A fix) |
| `inspect_relationships` | **Policy/tools** composing Core facts (not a new Skill) |
| Investigation state + cache + sufficiency hints | **Policy** |
| License/teaching prompt updates | **Policy** |
| Knowledge cards / ThreatAnalysisSkill | **Deferred (6C/6D)** |
| Player style prefs | **Player Model** (unchanged this phase) |

---

## H. DEV feedback provenance

| Record | Destination | Implementation | Status |
|---|---|---|---|
| L001 equal practical choice | Teaching policy | EFFECTIVELY_EQUAL license + teaching block | Prompt/policy |
| L002 no raw engine units | Teaching policy | Prefer ordinary language unless asked | Prompt |
| L003 material pieces | Verification (6A) + summary fix | Corrected up/down summary | **Fixed** |
| L004 BEST needs mechanism | Evidence sufficiency | hints after BEST+why | Policy |
| L005 relationship first | Teaching policy | Adaptive pattern in prompt + context digest | Policy |
| L006 opponent replies | Candidate policy | Featured-reply requirements in prompt/hints | Policy (no auto-search every SAN) |
| L007 no false maxims | Teaching policy | Explicit ban on universalizing local tactics | Policy |

Not indiscriminately “deployed” as knowledge cards.

---

## I. Regression and targeted validation

| Suite | Result |
|---|---|
| Coach full | **87 passed** |
| Material Phase 6A tests | **8 passed** |
| New Phase 6B unit/integration | `tests/test_investigation_phase6b.py` |

Targeted deterministic DEV artifact (no manufactured human scores):

`eval/framework/experiments/phase6b/targeted_dev_validation.json`

- Material summary pass: true  
- Move-review detection on 5/6 DEV questions  
- Policy coverage flags for equal/why paths  

**Blind human B vs 6B compare:** not run in this task — prepare via existing blind UI if desired; mark pending. Do not treat auto checks as EG/PV scores.

**Negative control:** prompt + `inspect_relationships` caution instruct not to treat every visible relationship as the explanation; unit tests ensure digest filters unknown fact kinds.

Phase 6A material metaphor rejection preserved (`test_material_phase6a.py`).

---

## J. Actual computational overhead

| Item | Overhead |
|---|---|
| Extra LLM calls | **0** mandatory |
| `inspect_relationships` | 0–1 `/v1/position` (+ optional short `/v1/move`s) when chosen |
| `review_move` cache | **reduces** duplicate review searches |
| Prompt size | +~1–2KB system text |
| Stockfish nodes | unchanged |

Quality vs cost: deeper investigation is **opt-in** when sufficiency hints say the question is unanswered; not forced on every request.

---

## K. Remaining unsupported reasoning / verification boundaries

- Strategic claims still largely outside mechanical verify.
- Opponent-reply quality not auto-scored for every mentioned SAN.
- Hypothesis status from `inspect_relationships` is audit metadata, not a supported claim.
- Unsubmitted prose can still escape verification.
- No trapped-piece / mobility Core fact yet.

---

## L. Missing analytical capabilities for later phases

1. Restricted mobility / trapped piece detection (Core or narrow skill).  
2. Threat / forcing-move enumeration composed from attacks+search.  
3. Conditional knowledge cards (Phase 6C) for recurring DEV patterns.  
4. Opening and endgame teaching packs (product scope).  
5. Richer difference facts after captures (structure/development summaries).

---

## M. Recommended Phase 6C scope

- Curated **DEV-only** conditional knowledge cards (pin pile-up, trapped rook triggers, development vs greedy captures) as retrieval hints to Policy.  
- Do not copy FINAL_TEST Ideal text.  
- Measure whether cards improve hypothesis proposal quality without CE regressions.  
- Defer full ThreatAnalysisSkill until cards + 6B policy show residual gaps.

---

## N. Changed files, branch and commit

**Branch:** `jitarth/phase6b-hypothesis-investigation-policy`

Primary files:
- `services/chess-engine/chess_service/rules/material.py` (+ chessref parity, material tests)
- `services/coach/coach/investigation.py` (new)
- `services/coach/coach/{prompts,tools,agent}.py`
- `services/coach/tests/test_investigation_phase6b.py`
- `eval/reports/phase6b_hypothesis_investigation_policy.md`
- `eval/framework/experiments/phase6b/targeted_dev_validation.json`

### Representative before/after (operational, from design + tests)

**Before (System C / 6A policy):** `review_move` → BEST/NONE → answer names the move; relationship under-explained; possible second review_move.

**After (6B):** context lists known pins/hanging; `review_move` returns `investigation_hints`; optional `inspect_relationships` records hypothesis; duplicate review returns `reused`; teaching prompt requires local mechanism without universal maxims.

Traces remain tool/evidence only — no claim of internal LLM reasoning.

---

*Phase 6B complete as a focused Policy/orchestration improvement with a bounded Core material-summary fix.*

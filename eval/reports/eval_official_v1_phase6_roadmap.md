# Phase 6+ development roadmap

**Status (2026-12-08):** Phase 6A–6D.3 complete. Cumulative C/D human evaluation and Phase 6E are **deferred**. Next: **Phase 7 — Opening Intelligence**.

**Phase 6A:** Implemented on `jitarth/phase6a-verification-reliability` — see `eval/reports/phase6a_verification_reliability.md`.  
**Phase 6B:** Implemented on `jitarth/phase6b-hypothesis-investigation-policy` — see `eval/reports/phase6b_hypothesis_investigation_policy.md` (hypothesis investigation, orchestration, teaching policy; material summary up/down fix).  
**Phase 6C:** Implemented on `jitarth/phase6c-conditional-chess-knowledge` — see `eval/reports/phase6c_conditional_chess_knowledge.md` (conditional knowledge library + retrieval + live on/off diagnostics).

**Phase 6D.3:** Implemented on `jitarth/phase6d3-strategic-reasoning` at feature commit `79b5621` — see `eval/reports/phase6d3_strategic_reasoning_skill.md` (Strategic Reasoning skill, positional plan investigation, live 6D.2-toggle vs 6D.3 compare).

**Phase 6D.2:** Implemented on `jitarth/phase6d2-tactical-mechanism-analysis` — see `eval/reports/phase6d2_tactical_mechanism_analysis.md`.

**Phase 6D.1:** Implemented on `jitarth/phase6d1-threat-analysis-skill` — see `eval/reports/phase6d1_threat_analysis_skill.md` (Threat Analysis skill, material ahead/behind regression, live 6C-toggle vs 6D.1 compare).

**Cumulative C/D evaluation:** Prep + auto-eval complete; status `HUMAN_EVALUATION_DEFERRED` — see `eval/framework/experiments/phase6_cumulative/STATUS.md` and `eval/reports/phase6_cumulative_cleanup.md`.

**Inputs:** Official baseline FAIL on EG gate but PASS on CE/unsupported-proxy/efficiency; DEV learning proposals L001–L007; confirmed verifier material gap (L003).  
**Constraint:** Do **not** train on FINAL_TEST Ideal Reasoning / corrections. Motivate from DEV; validate on DEV + fresh cases.

## Revised sequence

| Stage | Status |
|---|---|
| Phase 6A–6D.3 analytical skills | **Completed** |
| Cumulative C/D human evaluation | **Deferred** |
| Phase 7 — Opening Intelligence | **Next** |
| Phase 8 — Endgame Intelligence | Planned |
| Phase 9 — Integrated coaching and game review | Planned |
| Phase 6E feedback-driven improvement | Deferred until analytical capabilities are more complete |
| Final comprehensive evaluation | After integration |

## Immediate priorities (rank order)

### P1 — Material / factual claim verification (Core · Verification)

| | |
|---|---|
| **DEV evidence** | L003 — false “four pawns up” marked supported |
| **Problem** | Verifier accepts bad material metaphors / piece-count mismatches |
| **Solution** | Piece-delta checks; reject pawn-equivalent glosses as primary material claims |
| **Expected** | ↓ CE, ↑ CC without new LLM calls |
| **Overhead** | Negligible CPU |
| **Deps** | Existing verify path |
| **Validate** | DEV cases with material claims + unit tests |
| **Complexity** | Low–medium |

### P2 — Teaching policy when EFFECTIVELY_EQUAL / BEST (Policy)

| | |
|---|---|
| **DEV evidence** | L001 practical choice; L004 concrete line when large gap; L005 relationship-first |
| **Problem** | Licenses stop fabrications but answers can under-teach; official EG didn’t rise |
| **Solution** | Policy templates: (a) equal → practical recommendation + optional sharp line; (b) BEST large gap → 1–2 verified instructive replies; (c) name board relation before SAN |
| **Expected** | ↑ PV/PLA/EG without ↑ CE if lines verified |
| **Overhead** | +0–1 `explore_line` when gated |
| **Deps** | `review_move` modes; verify |
| **Validate** | DEV S2/S1 contrast cases blind redo |
| **Complexity** | Medium — **not** a new skill |

### P3 — Routing / evidence-sufficiency stop conditions (Policy · Orchestration)

| | |
|---|---|
| **DEV / official** | Redundant tool stacks; C still sometimes skips `review_move` |
| **Problem** | Over/under investigation |
| **Solution** | Prefer single `review_move` for move-review; stop when license+anchor sufficient |
| **Expected** | Stable latency/cost; fewer conflicting narratives |
| **Overhead** | Should **reduce** calls |
| **Validate** | Tool-trace metrics on DEV |
| **Complexity** | Medium |

## Next wave (after P1–P3)

| Priority | Layer | Why | Complexity |
|---|---|---|---|
| P4 Conditional chess principle library | Knowledge | DEV L005/L001 patterns as curated cards, not FINAL_TEST text | Medium |
| P5 Threat / tactical mechanism helpers | Skills (narrow) | Only if routing gaps remain after P2–P3 | Medium–high |
| P6 Human material/eval language filter | Verification + Policy | L002 engine units | Low |
| P7 Game-review / opening / endgame packs | Skills | Product breadth; not baseline blockers | High |
| P8 Personalized teaching | Player Model | After core reliability/teaching stable | High |
| P9 Feedback-driven policy from **DEV** only | Policy | Separate from FINAL_TEST isolation | Medium |

## Explicit non-goals for early Phase 6

- Multi-agent rewrite  
- Unconditional extra LLM judge calls  
- Training on FINAL_TEST ideals/corrections  
- Claiming B→C isolates licenses vs `review_move`

## Validation strategy

1. Unit tests for verifier material rules.  
2. DEV paired blind (same rubric) before/after each priority.  
3. Auto: S1 recall, CE proxy, cost/latency, review_move usage.  
4. New independent cases if needed — **not** FINAL_TEST hill-climbing.

## Suggested sequence

**Phase 6a:** P1 + P6 (verification/language) → measure CE/CC on DEV.  
**Phase 6b:** P2 teaching policy + P3 routing → measure EG/PV/PLA + cost.  
**Phase 6c:** P4 knowledge cards as needed.  
Defer P5/P7/P8 until 6a–6b show residual gaps.

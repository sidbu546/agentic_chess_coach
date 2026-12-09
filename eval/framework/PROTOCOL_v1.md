# KnightLife Evaluation Protocol v1.0

**Status:** proposed redesign — awaiting approval before official held-out runs  
**Date:** 2026-11-26  
**Supersedes for new claims:** historical Phase 3–5 protocol (`eval/PROTOCOL.md`)  
**Does not erase:** historical B/C results, datasets, or ratings

---

## 1. Purpose

Measure whether architectural components of KnightLife improve:

1. **Chess intelligence** — correct analysis  
2. **Agentic intelligence** — efficient skill selection and investigation  
3. **Coaching intelligence** — educational, question-resolving guidance  
4. **Adaptive intelligence** — improvement via validated feedback (future experiments only)

This protocol defines *how* we measure. It does not implement new skills or change agent behavior.

---

## 2. Research dimensions → metrics

| Dimension | Primary human metrics | Primary automatic / agent metrics |
|---|---|---|
| A. Chess intelligence | CC, CIC, critical-error rate | Move recommendation quality; claim factual precision; task-specific S1/S2/S3 |
| B. Agentic intelligence | (indirect via EG/QR) | Skill selection P/R; redundant calls; searches; tokens; latency; cost |
| C. Coaching intelligence | EG, QR, PV, PLA | License compliance (when applicable); fallback rate |
| D. Adaptive intelligence | Future holdout Δ after learning | Future — not claimed from feedback collection alone |

---

## 3. Registered systems (see `registries/systems.yaml`)

| ID | Role | Status |
|---|---|---|
| A | Vanilla Luna (no tools) | Defined; runs on demand |
| B | Engine-grounded baseline | Frozen historical + reproducible |
| C | B + `review_move` + licenses | Frozen historical + reproducible |
| D | Orchestration-optimized | Future |
| E | Multi-skill | Future |

Every run records: system ID, git commits, prompt/tool hashes, model alias **and resolved version if available**, provider, sampling/effort, engine version, budgets, dataset version, **protocol version**, timestamp, feature flags.

---

## 4. Dataset roles

| Role | Use |
|---|---|
| DEVELOPMENT | Skill/prompt debug; metric calibration |
| HUMAN_FEEDBACK_LEARNING | Eligible corrections for future policy learning |
| VALIDATION | Choose among candidates |
| FINAL_TEST | Frozen confirmatory holdout — never for optimization |
| HISTORICAL_TEST | Prior holdouts that influenced design (incl. original 35 TEST) |

Original 118-case membership is preserved. New FINAL_TEST must be freshly sampled with leakage controls (`dataset/leakage_plan.md`).

---

## 5. Human answer-quality rubric (six metrics)

Anchored 1–5 ordinal scales. Score independently. Allow `NOT_APPLICABLE` / `UNABLE_TO_JUDGE`.

1. **CC** — Chess Correctness  
2. **EG** — Evidence Grounding  
3. **CIC** — Chess Insight Coverage  
4. **QR** — Question Resolution  
5. **PV** — Pedagogical Value  
6. **PLA** — Player-Level Alignment  

Plus: **critical_error** (bool), **acceptable** (bool), pairwise preference, optional qualitative / Ideal Reasoning.

Full anchors and discrimination guidance: `human/annotation_handbook.md`.

### Rater model (v1.0 operational)

- **Sole human evaluator** for the current evaluation process (developer-coach).  
- Multi-rater support remains in the UI/stats toolkit but is **not required**.  
- **No mandatory** inter-rater agreement or Cohen’s κ for approval gates.  
- **Limitation:** human scores are single-rater subjective judgments — not independent expert consensus or population preferences. Always report complementary mechanical metrics (Stockfish reference, claim factual precision, execution cost/routing).

Keep human coaching-quality dimensions separate from mechanically verifiable chess correctness where possible.

**Legacy 4-question rubric** remains historical only — do not merge scores across rubric versions.

---

## 6. Optimization ideology (constrained multi-objective)

**Priority 1:** CC, EG, low critical-error rate  
**Priority 2:** CIC, QR  
**Priority 3:** PV, PLA  
**Constraints:** cost, latency, tool calls, engine searches, tokens  

No single weighted composite is “validated science.” Components need prospective hypotheses (`registries/hypotheses.yaml`).

---

## 7. Feedback isolation

| Source | Eligible for learning? |
|---|---|
| FINAL_TEST ratings | **No** |
| DEVELOPMENT / LEARNING | Yes (after validation) |
| HISTORICAL_TEST if later used for learning | Retire from confirmatory use |

Human comments are not chess truth. Policy updates require evidence validation and DEV evaluation — not automatic.

---

## 8. Approval gates (before official evaluation)

See `eval/reports/eval_official_v1_prep.md` and `experiments/official_v1/`.  
FINAL_TEST dataset `final_test_v1.0` is prepared.  

**DEV calibration (sole rater) is complete** for this project. Do not run confirmatory FINAL_TEST inference until acceptance criteria are approved and B/C configs are pinned. Do not wait for a second rater.

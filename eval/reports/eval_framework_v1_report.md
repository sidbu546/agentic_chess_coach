# Evaluation framework redesign — final report (Stages 1–5)

**Date:** 2026-11-26  
**Protocol:** v1.0 (`eval/framework/PROTOCOL_v1.md`)  
**Phase 6:** not started  
**Official held-out evaluation:** not executed (awaiting approval)

---

## A. Audit findings and weaknesses of the previous evaluation

See `eval/reports/eval_framework_audit.md`.

Highlights:
- S2/S3 automatic metrics are **keyword heuristics**; B human DEV invented rate disagreed with keywords.
- B/C automatic scorers shared code, but C added routing metrics; narrative mixed annotation styles.
- Model recorded as OpenRouter **alias only** — no resolved snapshot.
- Chess-engine **git commit differed** between historical B and C runs.
- Phase 5 TEST taxonomy informed Phase 6 recommendations → original 35 TEST is **HISTORICAL_TEST** for new claims.
- Blind human TEST incomplete (partial single-rater, legacy 4-question rubric).
- Start-position soft leakage across DEV/TEST for some S4 cases.

Historical results are preserved, not reinterpreted.

---

## B. Final proposed research methodology

Four dimensions: Chess / Agentic / Coaching / Adaptive (D future-only).  
Registered systems A–E; constrained multi-objective optimization; hypothesis-driven experiments; DEV pilot before official FINAL_TEST. Full text: `eval/framework/PROTOCOL_v1.md`.

---

## C. Exact metric definitions

`eval/framework/registries/metrics.yaml` + `eval/framework/human/annotation_handbook.md`.

Six human metrics: **CC, EG, CIC, QR, PV, PLA** (1–5; N/A / Unable).  
Plus critical-error and acceptable flags.  
Automatic: claim precision, concept recall, move recommendation (Phase 3 ε semantics), task-specific (keyword proxies labeled), agent execution metrics with N/A rules.

No validated weighted composite.

---

## D. Dataset and split design

Preserve 118-case membership (`2026-11-23.1`).  
Remap original TEST → HISTORICAL_TEST for new confirmatory claims.  
Propose fresh FINAL_TEST **40–60** cases with cluster-before-split leakage controls (`dataset/leakage_plan.md`).  
n=35 cannot support strong stratum significance; more raters ≠ more positions.

---

## E. Experimental systems and controlled variables

`eval/framework/registries/systems.yaml` — A (vanilla), B (engine baseline), C (review_move), D/E future.  
Run manifests: `schemas/run_manifest_v1.json`.

---

## F. Baseline and ablation plan

`eval/framework/experiments/ablation_matrix.md` — A→B→C→D→E incremental; designed evidence-layer arms B0/B1/C_min/C_full **not prematurely executed**.

---

## G. Human evaluation workflow

Handbook + LAUNCH.md. Calibration on DEV → freeze rubric → independent raters → export immutable JSON → offline aggregation. Legacy 4-question ratings kept separate.

---

## H. Qualitative feedback architecture

`schemas/feedback_v1.json`: ratings, preferences, errors, corrections, confidence, provenance, `learning_eligible`.  
TEST roles blocked (`human/eligibility.py`). No automatic policy updates. Not weight RLHF.

---

## I. Statistical analysis methodology

`eval/framework/stats/`: per-metric means/medians/distributions; paired diffs; preference summaries with denominators; Cohen’s κ / weighted κ; case-level bootstrap CIs. Multiple ratings of one case ≠ independent chess cases.

---

## J. Available figure-generation capabilities

`eval/framework/figures/generate.py` — Figures 1, 3, 5, 7 JSON specs (+ optional matplotlib PNG). Pilot wrote `pilot/results/figures/`. Remaining figures (2,4,6,8–10) use the same pattern once data exists; do not fabricate numbers.

---

## K. Files and modules added or modified

**Added (primary):**
- `eval/framework/**` (protocol, registries, schemas, dataset integrity, human handbook/launch/eligibility, stats, figures, experiments, blind_ui, pilot, tests)
- `eval/reports/eval_framework_audit.md`
- `eval/reports/eval_framework_v1_report.md`
- `eval/__init__.py`

**Modified:**
- `eval/PROTOCOL.md` — pointer to v1.0; historical freeze retained

**Not modified:** agent behavior, chess skills, Luna weights, historical baseline raw outputs.

---

## L. DEV pilot results

- Script: `eval/framework/pilot/run_dev_pilot.py`
- Output: `eval/framework/pilot/results/`
- 6 DEV cases with frozen B and C answers; blind packet + sealed key
- Split integrity: OK (118 = 83+35)
- Synthetic ratings **only** to verify aggregation/figures pipelines — **not human judgments**
- UI: serve `pilot/results` and open `rater.html?data=pilot_packet.json&rater=NAME`

---

## M. Tests and known limitations

```bash
python3 -m unittest eval.framework.tests.test_framework_core -v
```

8 tests passing: eligibility, denominators, κ, bootstrap CI, blinding, split integrity.

Limitations:
- Claim-level / concept-recall annotation tooling specified, not fully productized.
- Live Stockfish panel from historical UI not re-ported into v1 rater (neutral reference slot present; extend as needed).
- System A not executed.
- Model snapshot resolution still depends on provider APIs.
- Start-position soft overlap in frozen dataset documented, not rewritten.

---

## N. Estimated annotation and inference workload

See `experiments/workload_estimate.md`.  
DEV pilot inference cost: **$0**.  
Official 40–60 × 2 systems × 2 raters: roughly **6–16 h/rater** plus calibration; inference budget TBD before ablation arms.

---

## O. Decisions requiring approval before official evaluation

1. Accept protocol v1.0 rubric and metric denominators as frozen for confirmatory runs.  
2. Approve remapping original 35 TEST → HISTORICAL_TEST for new claims.  
3. Approve fresh FINAL_TEST size (recommend 40–60) and sampling plan.  
4. Approve primary outcomes and prospective acceptance thresholds for the next B/C (or ablation) comparison.  
5. Approve whether to run the four-arm evidence-layer study and its budget.  
6. Confirm rater identities, calibration set, and timeline.  
7. Confirm System A is in scope for the first official matrix.  
8. Confirm sealed-key custody and who may unblind.

**Stop:** no Phase 6; no official holdout execution; no agent behavior changes from this work.

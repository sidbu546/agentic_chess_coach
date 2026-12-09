# Official evaluation v1.0 — preparation report

**Date:** 2026-11-26 (updated 2026-11-27 for sole-rater protocol)  
**Status:** Dataset + configs prepared. **DEV sole-rater calibration complete.** Confirmatory runs **not** executed. Phase 6 **not** started.

---

## A. Dataset preparation and leakage checks

| Pool | Version | n | Role |
|---|---|---:|---|
| Historical DEV | `2026-11-23.1` | 83 | DEVELOPMENT (preserved) |
| Historical TEST | `2026-11-23.1` | 35 | **HISTORICAL_TEST** (`roles_v1.json`) |
| Fresh holdout | `final_test_v1.0` | 60 | **FINAL_TEST** |

**FINAL_TEST allocation:** S1–S4 × 15. Built by `eval/scripts/build_final_test_v1.py` (seed `20261126`) **without** inspecting System A/B/C answers.

**Leakage:** Historical puzzle IDs / game URLs / resulting FENs excluded. Post-build hard FEN overlap vs historical: **0**. Internal FINAL_TEST position dups: **0**. S4 uses new `s4_ft_*` ids (`s4_final_test_v1.yaml`).

**Reference fields:** `reference_evidence`, `essential_concepts`, `applicable_metrics` on new cases. Not System C licenses.

**Predefined subsets** (`final_test_v1/index.json`): detailed annotation (12); optional System A human (20).

Artifacts: `eval/dataset/final_test_v1/`, `eval/dataset/roles_v1.json`.

---

## B. Model and engine configuration controls

See `eval/framework/experiments/official_v1/confounds_and_controls.md` and `config_system_{a,b,c}.json`.

**Must pin before launch:** identical chess-engine git commit for B and C; record prompt/tool hashes; interleaved A/B/C execution; resolve `model_resolved` when API allows, else document alias-only contemporaneous runs.

Do not change system behavior to improve scores.

---

## C. Final metric definitions

Unchanged from protocol v1.0 registries + handbook:

- Human: CC, EG, CIC, QR, PV, PLA + critical_error + acceptable + preference  
- Primary for hypothesis: unsupported causal claim rate (S2∪S3); human EG  
- Guardrails: S1 tactical recall; critical error rate  
- Keyword S2/S3 proxies: **exploratory only**

---

## D. Proposed acceptance criteria

Documented in `experiments/official_v1/acceptance_criteria.md`:

- ≥30% relative drop in unsupported causal claims (with low-base absolute exception)
- ≥ +0.3 mean paired EG (C−B)
- No S1 recall regression; no critical-error increase
- No material QR/PV deterioration (Δ ≤ −0.3)
- Cost/latency ≤ +20% mean

Engineering targets, not significance proofs. **Do not edit after seeing FINAL_TEST outputs.**

---

## E. Human pilot / sole-rater calibration

`eval/framework/human/CALIBRATION_DEV_PILOT.md` · `LAUNCH.md`

**Complete:** Jeet sole-rater export  
`eval/framework/pilot/results/caliberation_scores_jeet.json` (also `calibration_scores_jeet.json`).

Analysis: `eval/reports/dev_pilot_human_eval_analysis.md`.  
Protocol update: `eval/reports/eval_single_rater_protocol_update.md`.

Second rater / κ: **not required**. `compare_calibration.py` remains optional infrastructure.

---

## F. Expected annotation workload (sole rater)

Calibration: **done** (~1–2 h). Official B vs C × 60: **~8–16 h**. Detail subset +12: **+3–6 h**. Optional A subset: **+2–4 h**. Details: `workload_and_cost.md`.

---

## G. Estimated inference cost

~180 answers (A+B+C×60). Order-of-magnitude: mid–high tens to low hundreds USD; refine with DEV smoke after acceptance approval. Prefer **DEV smoke**, not FINAL_TEST peeking.

---

## H. Remaining methodological limitations

- **Sole human rater** — subjective coaching judgments; not multi-expert consensus or learner population.
- Luna snapshot may remain alias-only.
- B→C still bundles evidence skill + license prompts (ablation not required for this run).
- n=60 helps vs 35 but stratum n=15 still limited for significance.
- Soft thematic similarity (e.g. opening motifs) can remain even with FEN exclusion.
- Historical B/C TEST results stay preliminary; not re-labeled as v1 confirmatory.
- DEV n=6 findings inform priorities only — not broad claims.

---

## I. Final steps before the official run

1. ~~DEV calibration~~ **Done** (sole rater).  
2. Freeze handbook wording (single-rater + DEV teaching norms) — see annotation handbook updates.  
3. **Approve** acceptance criteria as written (or revise **before** any FINAL_TEST outputs).  
4. Pin chess-engine commit + record prompt/tool hashes for B and C.  
5. Optional: DEV-only inference smoke for cost.  
6. Approve launch → interleaved A/B/C on FINAL_TEST + **sole-rater** blind B/C human.

**Stop here until you approve steps 3–6.**

No Phase 6. No new chess skills. No automatic learning. No FINAL_TEST execution yet. Do not wait for a second rater.

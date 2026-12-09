# Protocol update — sole-rater evaluation + official prep

**Date:** 2026-11-27  
**Trigger:** Sole human evaluator for the project; DEV 6-case calibration complete.  
**Agent / Phase 6:** not started. Official baseline first.

---

## 1. Protocol changes

| Change | Detail |
|---|---|
| Rater model | **Sole human evaluator**; multi-rater UI/stats remain optional |
| Approval gate | Remove mandatory second rater, κ, inter-rater agreement |
| Calibration | 6-case DEV pilot **accepted as complete** |
| Rubric retained | CC, EG, CIC, QR, PV, PLA + CE + acceptable + preference + qualitative / Ideal Reasoning |
| Reliability complements | Document Stockfish, deterministic validation, claim checks, blind pairing, execution metrics |
| DEV findings | Preserved in analysis + learning-record proposals; **not deployed** |
| Docs updated | `PROTOCOL_v1.md`, `CALIBRATION_DEV_PILOT.md`, `LAUNCH.md`, `annotation_handbook.md`, `acceptance_criteria.md`, `execution_plan.md`, `workload_and_cost.md`, `official_v1/README.md`, `eval_official_v1_prep.md`, `compare_calibration.py` docstring, analysis report next-step |

**Explicit limitation (every human result table):** single-rater subjectivity — not independent expert consensus or population preferences.

---

## 2. Final evaluation metrics (unchanged set; aggregation clarified)

### Human (sole rater, blind B vs C on FINAL_TEST)

- CC, EG, CIC, QR, PV, PLA (1–5; N/A / Unable allowed)  
- critical_error, acceptable  
- pairwise preference + confidence  
- qualitative notes (Ideal Reasoning optional on official unless specified)

**Aggregation:** use the sole rater’s scores; pair within case. No mean-across-raters required.

### Mechanical / automatic (complement human coaching scores)

- Independent Stockfish reference (move agreement, gaps)  
- Deterministic legality / game-state  
- Claim-level factual precision / unsupported-claim rates  
- S1 tactical refutation recall  
- Exploratory keyword S2/S3 proxies (labeled exploratory)  
- Agent execution: tools, `review_move` usage, searches, tokens, $, latency  

### Acceptance gates (engineering; freeze before FINAL_TEST outputs)

From `acceptance_criteria.md`:

1. Unsupported causal claim rate on S2∪S3: ≥30% relative reduction C vs B (low-base absolute exception).  
2. Mean paired EG (C−B) ≥ +0.30.  
3. Guardrails: S1 recall C ≥ B; critical-error rate C ≤ B.  
4. No material QR/PV deterioration (mean paired Δ ≤ −0.30).  
5. Cost/latency means C ≤ 1.20 × B.

No weighted composite as primary. Preference reported, not a hard gate.

---

## 3. Accepted DEV findings (n=6; directional only)

Preserved in `eval/reports/dev_pilot_human_eval_analysis.md` and  
`eval/framework/pilot/results/analysis/learning_records_dev_pilot_v1.json`:

1. **C more reliable, sometimes excessively shallow** (`review_move` NONE/GRADUAL ↔ low PV/CIC).  
2. **Claim verifier material-description gap** (“four pawns up” marked supported).  
3. **Human-like explanations** need board relationships, concrete contrasts, practical choice when equal, transferable *local* principles — without raw eval units or false maxims.

Do **not** treat as broad performance claims. Do **not** implement improvements before official baseline.

---

## 4. Remaining methodological limitations

- Sole-rater coaching judgments  
- Developer-coach ≠ end-user population  
- FINAL_TEST n=60 / stratum 15 still limited for significance theater  
- Luna may be alias-only; B→C confounded (review_move + licenses together)  
- Historical Phase 5 TEST remains preliminary  
- Blind Stockfish UI aid can influence human scores (disclose)

---

## 5. Official A / B / C configurations

Templates: `eval/framework/experiments/official_v1/config_system_{a,b,c}.json`

| | A | B | C |
|---|---|---|---|
| Model | `~openai/gpt-luna-latest` (OpenRouter) | same | same |
| Effort | low / high | same | same |
| Tools | none | coach tools; **no** `review_move` | coach tools + **`review_move`** + licenses |
| Verifier | no | yes | yes |
| Engine | — | Stockfish 17.1 @ schema 0.3.0 | same pin as B |
| Dataset | `final_test_v1.0` FINAL_TEST | same | same |
| Max tool rounds | 0 | 6 | 6 |
| Learning eligible | false | false | false |

**Before launch:** set identical `chess_engine_commit` for B and C; record `prompts_sha256` / `tools_sha256` / `model_resolved` if available.

---

## 6. Exact next steps (official evaluation)

1. **You approve** acceptance criteria as frozen (or edit now — not after seeing FINAL_TEST answers).  
2. Pin chess-engine git commit; record prompt/tool hashes on B and C configs.  
3. Optional: DEV-only cost/latency smoke (not FINAL_TEST).  
4. Run interleaved **A → B → C** (or seeded permutation) on all 60 FINAL_TEST cases; write run manifests.  
5. Score automatic metrics (S1 recall, claims, exploratory keywords, execution).  
6. Build sole-rater blind B/C packet; score 60 cases under handbook.  
7. Annotate predefined detailed subset (12) after traces exist.  
8. Unblind offline; apply acceptance decision rule; **then** consider Phase 6 / teaching-elaboration work using DEV learning records on **independent** validation.

**Do not** wait for a second rater. **Do not** modify the agent yet.

---

## 7. Expected human annotation workload (sole rater)

| Block | Hours |
|---|---|
| DEV calibration | done (~1–2) |
| FINAL_TEST blind B/C (60) | ~8–16 |
| Detailed claim subset (12) | ~3–6 |
| Optional System A human (20) | ~2–4 |
| **Likely official total** | **~11–22** (+ optional A) |

---

## 8. Stop line

Official baseline establishment is next. Feedback-driven agent changes and Phase 6 wait until after that baseline.

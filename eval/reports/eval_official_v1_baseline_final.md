# Official v1 Baseline Evaluation — Final Report (Sole Rater)

**Status:** Human evaluation locked · systems unblinded · baseline frozen  
**Protocol:** `1.0` · **Dataset:** `final_test_v1.0` · **Rater:** `jeet` (sole)  
**Submitted:** `2026-12-05T17:21:22.909Z` · **Learning eligible:** `false`  
**Do not** claim inter-rater agreement or expert consensus. **Do not** retune the agent against this FINAL_TEST set.

**Artifacts**

| Deliverable | Path |
|---|---|
| Locked human scores | `eval/framework/experiments/official_v1/blind_eval/results/locked/` |
| Analysis JSON | `eval/framework/experiments/official_v1/analysis/` |
| Figures | `eval/framework/experiments/official_v1/figures/` (+ `eval/reports/figures/official_v1/`) |
| Baseline manifest | `eval/framework/experiments/official_v1/baseline_manifest.json` |
| Acceptance freeze | `eval/framework/experiments/official_v1/acceptance_criteria.md` |
| Phase 6 roadmap | §10 below + `eval/reports/eval_official_v1_phase6_roadmap.md` |

---

## 1. Human evaluation validation

| Check | Result |
|---|---|
| Source | `blind_scores_jeet_official_v1_final_test_bc24.json` |
| Immutable lock | `…/results/locked/…LOCKED.json` · sha256 `bb769f65…b3ef` |
| Cases scored | **23/23** presented packet items |
| Both answers rated | Yes (blind A & B → systems B & C) |
| Rubric 1–5 + CE/acceptable | Complete on all cells |
| Qualitative / Ideal Reasoning | Qual notes on most answers; Ideal Reasoning on **21/23** |
| Packet association | Score IDs match `blind_packet.json` and `sealed_key.json` exactly |
| Pilot / synthetic | **Not included** (`FINAL_TEST`, `learning_eligible=false`) |
| Duplicates / outdated | Single submitted export; locked before analysis |

### Why 23 instead of 24?

Prospective `human_eval_subset_24` included `s4_ft_underpromotion-need`. B/C generation failed on illegal FEN (`OPPOSITE_CHECK`). That case was excluded from the blind packet **after** selection, before human rating.

| Effect | Assessment |
|---|---|
| Selection bias in the original 24? | **No** — selection was seeded pre-answers |
| Coverage | Human S4 is **5** not 6; other strata still 6 |
| Reporting | All human denominators use **n=23** (or stratum n); do not extrapolate to 60 |

Scores were **not** altered.

---

## 2. Official human results (unblinded B vs C)

**n = 23** paired cases · sole rater · bootstrap 95% CI on means/deltas is descriptive only.

### Rubric means (1–5)

| Metric | B mean / median | C mean / median | Mean Δ (C−B) | 95% CI (Δ) |
|---|---|---|---|---|
| CC | 3.87 / 4 | 4.04 / 5 | **+0.17** | [−0.22, +0.57] |
| EG | 4.09 / 5 | 3.91 / 5 | **−0.17** | [−0.65, +0.26] |
| CIC | 3.52 / 4 | 3.52 / 4 | **0.00** | [−0.39, +0.39] |
| QR | 3.74 / 4 | 3.87 / 4 | **+0.13** | [−0.22, +0.52] |
| PV | 3.30 / 3 | 3.52 / 4 | **+0.22** | [−0.30, +0.78] |
| PLA | 3.65 / 4 | 3.65 / 4 | **0.00** | [−0.48, +0.44] |

### Critical error & acceptability

| | B | C |
|---|---:|---:|
| Critical error | **11/23 (47.8%)** | **6/23 (26.1%)** |
| Acceptable | 13/23 (56.5%) | 15/23 (65.2%) |

### Preference (system-level after unblind)

| C preferred | B preferred | Tie | Unable |
|---:|---:|---:|---:|
| **10** | 8 | 4 | 1 |

Mean rater confidence: **3.70** (n=23).

### By stratum (n)

| Stratum | n | Pref C/B/tie/unable | CE rate B → C | Mean EG Δ |
|---|---:|---|---|---:|
| S1 | 6 | 2 / 3 / 1 / 0 | 0.33 → 0.17 | −0.67 |
| S2 | 6 | 2 / 2 / 2 / 0 | 0.33 → 0.33 | −0.33 |
| S3 | 6 | 4 / 1 / 0 / 1 | **1.00 → 0.33** | +0.33 |
| S4 | 5 | 2 / 2 / 1 / 0 | 0.20 → 0.20 | 0.00 |

**Unsupported-causal proxy** (S2∪S3, n=12): EG≤2 **or** critical_error  
B **8/12 (66.7%)** → C **4/12 (33.3%)** · relative reduction **50%**.

Machine-readable: `analysis/human_metrics.json`, `unsupported_causal_proxy.json`, `human_unblinded_rows.json`.

---

## 3. Automated A/B/C (FINAL_TEST)

| System | Completed | Errors |
|---|---:|---:|
| A | 60/60 | 0 |
| B | 59/60 | 1 (`s4_ft_underpromotion-need`) |
| C | 59/60 | 1 (same) |

### S1 tactical refutation recall (n=15)

| A | B | C |
|---:|---:|---:|
| 0.60 | **1.00** | **1.00** |

### Claims / verification

| | A | B | C |
|---|---|---|---|
| Claims checked | n/a (no verifier) | 293/293 | 235/235 |
| Coverage | — | 1.0 | 1.0 |
| Verdicts | — | 292 supported, 1 unverifiable | 235 supported |

Do **not** treat strategic prose as mechanically verified beyond claim objects.

### Tools / engine / review_move

| | A | B | C |
|---|---:|---:|---:|
| Mean tools/answer | 0 | 2.61 | 2.36 |
| Mean engine searches | 0 | 2.43 | 2.15 |
| `review_move` used | — | 0/59 | **41/59** |
| Fallbacks | 0 | 0 | 0 |

### Latency & cost (ops means)

| | A | B | C |
|---|---:|---:|---:|
| Mean latency (ms) | 52043 | 27876 | **22931** |
| p95 latency (ms) | 112631 | 57793 | 54494 |
| Mean $/answer | 0.0038 | 0.0021 | **0.0016** |
| Total $ (approx) | 0.229 | 0.124 | 0.098 |

**Unavailable (not manufactured):** dedicated expected-score-loss scorer; standalone move-legality rate beyond verifier claims.

### Exploratory keyword proxies (not gates)

| | A | B | C | n |
|---|---:|---:|---:|---:|
| S2 invented superiority | 0.067 | 0.067 | 0.067 | 15 |
| S3 tactic keywords | 0.40 | 0.20 | 0.267 | 15 |

---

## 4. Architectural contribution

### A → B (tools + Stockfish + verification)

**Measured:** Large gain in S1 recall (0.60 → 1.00); claim verification appears; latency/cost drop vs vanilla long reasoning.  
**Interpretation:** Deterministic chess tools fix a large class of tactical recommendation failures that a standalone Luna cannot reliably solve under this protocol.

### B → C (`review_move` + licenses — **combined** intervention)

**Measured**

- Critical errors ↓ (47.8% → 26.1%)
- Unsupported proxy on S2∪S3 ↓ 50%
- Slight preference lean to C (10–8–4)
- S1 recall tied at ceiling
- Mean EG **did not** rise (−0.17); CIC/PLA flat; QR/PV small positive
- C cheaper/faster than B in this run

**Not isolated:** Cannot attribute gains to licenses vs `review_move` alone.

### A → C (cumulative)

C inherits B’s tactical floor and adds safer stance on many S3 cases, at lower mean cost than A or B here.

### Reliability vs explanatory depth (DEV revisit)

DEV (n=6): C safer, sometimes shallower (PV/CIC dips).  
**Official:** CE improvement **replicates**; PV mean Δ is **slightly positive** (+0.22) with wide CI; EG mean Δ **negative**.  
So the trade-off is **not** a simple “safer but shallower on all teaching metrics.” Official pattern: **fewer catastrophic errors**, but **not** a clear EG win; teaching depth mixed.

---

## 5. Acceptance criteria assessment

Frozen file: `acceptance_criteria.md`. **Not modified after seeing results.**

| Criterion | Target | Observed | n | Status |
|---|---|---|---|---|
| Unsupported causal proxy | ≥30% rel. ↓ (or near-zero rule) | 66.7% → 33.3% (−50% rel.) | 12 S2∪S3 | **PASS** |
| EG paired gain | mean Δ ≥ +0.30 | **−0.17** | 23 | **FAIL** |
| S1 recall guardrail | C ≥ B | 1.00 = 1.00 | 15 | **PASS** |
| CE guardrail | C ≤ B | 26.1% ≤ 47.8% | 23 | **PASS** |
| QR no material ↓ | Δ ≥ −0.30 | +0.13 | 23 | **PASS** |
| PV no material ↓ | Δ ≥ −0.30 | +0.22 | 23 | **PASS** |
| Latency | C ≤ 1.2×B | 0.82× | ~60 | **PASS** |
| Cost | C ≤ 1.2×B | 0.76× | ~60 | **PASS** |
| **Overall engineering accept C>B** | all above | EG miss | — | **FAIL** |

Engineering thresholds ≠ statistical proof of superiority.

---

## 6. Failure patterns (taxonomy)

Frequencies are **mention events** (system×case), not independent samples. FINAL_TEST Ideal Reasoning / corrections remain **evaluation-only**.

| Category | Signal | Confidence |
|---|---|---|
| Critical chess/grounding errors | B 11, C 6 of 23 | Confirmed (human CE) |
| Evidence insufficiency / weak EG | EG≤2 events; EG Δ negative | Confirmed for EG scores; cause mixed |
| Excessive conservatism / shallow teaching | PV≤2 with EG≥3 cases; DEV L004/L001 | Partially supported |
| Pedagogical takeaway failures | Notes: unnecessary/wrong “lessons” | Hypothesis from qualitative |
| Chess insight gaps | CIC≤2 events | Confirmed as scores |
| Question resolution | QR≤2 events | Confirmed as scores |
| Verification / material language | DEV L003 gap intentionally unfixed | Confirmed in DEV architecture; not re-proven here |
| Dataset / reference | Illegal underpromotion FEN | Confirmed |
| Routing / candidate-gen | Trace-level needs DEV follow-up | Hypothesis |

Details: `analysis/failure_taxonomy.json`.

---

## 7. DEV findings still strongest for Phase 6

Keep `learning_records_dev_pilot_v1.json` separate from FINAL_TEST.

| DEV item | Official support | Phase 6 priority |
|---|---|---|
| C safer (fewer CE) | **Yes** | Preserve licenses/`review_move` safety |
| Material verifier gap | Architecture still present | **Immediate** |
| Board-relationship-first teaching | Still needed (PV/CIC mixed) | High (policy, DEV-validated) |
| Practical choice when equal | S2 prefs mixed; both systems struggle | High (DEV L001) |
| Concrete contrast lines when BEST | EG not improved by C alone | High (evidence interpretation) |
| No raw engine units / better material language | Qualitative continues to ding teaching | Medium–high |

---

## 8. Figures

See `eval/framework/experiments/official_v1/figures/` (`index.json` + SVG bars). Canvas companion for interactive view.

---

## 9. Frozen baseline

`baseline_manifest.json` records dataset IDs, human subset, locked scores hash, pins, configs, completeness, acceptance outcome, confounds.

**Rule:** Official numbers stay fixed. Future work uses DEV + new independent cases — not repeated FINAL_TEST tuning.

---

## 10–11. Answers to the core questions

1. **vs standalone LLM:** Tools+engine (A→B) are the large measured jump on tactics (S1 0.60→1.00) and enable verification.  
2. **Structured evidence (B→C):** Fewer critical errors and fewer S2/S3 unsupported-proxy failures; **not** a clear EG mean gain. Combined intervention only.  
3. **Does well:** Tactical recall at ceiling (B/C); lower CE and cost for C; claim check coverage high when claims emitted.  
4. **Still fails:** High absolute CE (even C 26%); EG primary target missed; teaching depth inconsistent; verifier material gap remains.  
5. **Reliability vs depth:** Safer (CE) yes; “shallower” not uniform — PV slightly up, EG slightly down.  
6. **Next:** See Phase 6 roadmap (verifier material, teaching policy on equal/BEST positions, routing/sufficiency) — DEV-motivated, validate on DEV/new cases.  
7. **Measurement:** DEV paired blind + auto S1/claims/cost; never this FINAL_TEST for hill-climbing.

**Stop:** No production agent changes; no Phase 6 implementation until plan approved.

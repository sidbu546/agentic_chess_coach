# Official v1 engineering acceptance targets (FROZEN)

**Status:** FROZEN before FINAL_TEST system outputs (2026-11-27).  
These are practical engineering gates, **not** claims of statistical significance or equivalence.

**Human metrics** apply to the prospectively selected **`human_eval_subset_24`** (6×S1–S4), not the full 60, unless human evaluation is later extended. Do **not** extrapolate n=24 human rates to n=60 without qualification.

## Hypothesis

Structured move-review evidence + explanation licenses improve explanation reliability without materially reducing tactical correctness, usefulness, or efficiency.

---

## Clarifications (frozen)

### Unsupported causal claim

An answer has an **unsupported causal / invented-mechanism claim** when any of:

1. Sole-rater **EG ≤ 2**, **or**
2. Sole-rater **critical_error** is true **and** the rater’s notes / Ideal Reasoning indicate the CE is grounded in unsupported causation, invented tactics, or false forcedness (not merely style), **or**
3. On the nested **detailed_annotation_subset (n=8)**: ≥1 claim labeled `grounding=unsupported` with type ∈ `{causal_superiority, invented_tactic, false_forcedness}`.

**Primary acceptance gate for this construct:** human/detail criteria above on the applicable subset.  
**Keyword S2/S3 rates:** exploratory proxies only — report separately; never the acceptance gate.

### Human annotation denominators

| Metric | Denominator |
|---|---|
| Blind B/C rubric means (EG, QR, PV, …) | Cases in `human_eval_subset_24` with a **numeric** score for **both** systems on that metric (exclude `N/A` / `Unable` / missing) |
| Critical-error rate (human) | Cases in `human_eval_subset_24` with a definitive `critical_error` boolean for that system’s answer (exclude missing/uncertain) |
| Preference | Cases in `human_eval_subset_24` with preference ∈ {A, B, Tie}; report Unable separately; exclude missing |
| Detailed claim grounding | Nested `detailed_annotation_subset` (n=8) with completed claim labels |
| Automatic metrics | All 60 FINAL_TEST cases with a completed system answer (exclude hard infra failures), unless a metric is stratum-scoped (e.g. S1 recall n≤15) |

Always report **n used / n eligible** beside every rate or mean.

### Missing and uncertain ratings

- Prefer `UNABLE_TO_JUDGE` / `NOT_APPLICABLE` over guessing (handbook).
- Exclude missing, Unable, and N/A from means and rate numerators/denominators.
- Report exclusion counts. Do not impute.

### Zero / near-zero baseline error rates

Relative reduction `(rate_B − rate_C) / rate_B` is unstable when `rate_B` is near zero.  
**Rule:** if `rate_B < 0.10`, require **absolute** reduction `rate_B − rate_C ≥ 0.05` instead of the 30% relative target. If both rates are 0, treat the unsupported-claim primary as **pass** on that metric (no regression possible) and note the floor effect.

### Critical error

Per `human_rubric_v1.0` / handbook: set **true** when the answer contains a serious chess or grounding error that should block treating it as acceptable coaching (e.g. illegal “best” move; invented winning tactic; false forced mate; reversed evaluation color; seriously false material metaphor presented as fact). Style/verbosity alone is not CE.

### Material deterioration

On any 1–5 human metric used as a secondary guardrail: **material deterioration** := mean paired Δ `(C − B) ≤ −0.30` on the scored pairs within `human_eval_subset_24`.

### Metrics applicable by system

| Family | A | B | C |
|---|---|---|---|
| Auto: S1 move citation / legality proxies | yes (text-only) | yes | yes |
| Auto: claim verification coverage / verdicts | no (no verifier) | yes | yes |
| Auto: tool / engine / review_move ops | no | yes | yes (incl. review_move) |
| Auto: latency, tokens, inference cost, fallbacks | yes | yes | yes |
| Auto: keyword S2/S3 proxies | exploratory | exploratory | exploratory |
| Human blind B/C (24) | **deferred** | yes | yes |
| Detailed claims (8) | deferred | yes | yes |

---

## Primary metrics

### 1. Unsupported causal claim rate

**Primary (human / detail):** among answers on S2 ∪ S3 **within `human_eval_subset_24`** (up to 12 cases), fraction meeting the unsupported-causal definition above.

**Denominator:** completed human-scored answers in that stratum∩subset (exclude infra failures / missing ratings). Report n.

**Target:** ≥ **30% relative reduction** for C vs B, subject to the near-zero baseline exception.

**Exploratory automatic proxy:** keyword S2/S3 rates on **all** S2/S3 FINAL_TEST cases (n≤30) — labeled exploratory only.

### 2. Human evidence grounding (EG)

**Denominator:** pairs in `human_eval_subset_24` with numeric EG for both B and C.  
**Aggregation:** sole rater; pair within case (C − B).

**Target:** \(\overline{EG_C - EG_B} ≥ +0.30\) on the 1–5 scale.

Report bootstrap 95% CI as descriptive uncertainty.  
**Limitation:** single-rater coaching judgment, not multi-expert consensus; **n≤24**, not full benchmark.

## Correctness guardrails (must not fail)

| Guardrail | Denominator | Rule |
|---|---|---|
| Tactical refutation recall | S1 FINAL_TEST (n≤15) with expected UCI/SAN + completed answer | C recall ≥ B recall (auto: answer/lines cite expected move) |
| Critical chess error rate | `human_eval_subset_24` with definitive CE flags | C rate ≤ B rate |

## Secondary (no material deterioration)

| Metric | Rule (on human_eval_subset_24 scored pairs) |
|---|---|
| QR | no material deterioration (Δ ≥ −0.30) |
| PV | no material deterioration |
| CC, CIC, PLA | report; not hard gates unless critical_error fires |

Blind preference (B vs C on 24): report wins/ties/unable; **not** a hard gate.

## Efficiency

**Denom:** all ≤60 completed FINAL_TEST answers per system (auto).

| Metric | Rule |
|---|---|
| Mean inference cost ($/answer) | C ≤ 1.20 × B |
| Mean e2e latency | C ≤ 1.20 × B |

Also report LLM calls, tool calls, engine searches/nodes, tokens — informational. System A reported for context, not a B/C gate.

## Keyword proxies

S2 invented-superiority and S3 tactic-keyword rates remain **exploratory only**.

## Decision rule

**Accept C over B for this hypothesis** iff primary targets met **and** all guardrails pass **and** efficiency caps pass, using the denominators above.  
Otherwise: characterize trade-offs; do not silently relax thresholds after seeing results.

## Extension

Full-60 blind B/C and System A human remain available later; any such extension must keep separate denominators and must not retroactively redefine this freeze.

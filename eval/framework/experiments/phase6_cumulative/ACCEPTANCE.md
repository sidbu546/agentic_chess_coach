# Phase 6 cumulative C vs D — prospective acceptance criteria

**Frozen before answer generation.**  
**Dataset:** `phase6_cumulative_cd_v1` (24 cases).  
**Sole human evaluator:** Jeet.  
**Engineering targets — not statistically validated thresholds.**

## Metrics retained

CC, EG, CIC, QR, PV, PLA (1–5); critical_error; acceptable; pairwise preference; confidence; qualitative corrections; Ideal Reasoning.

## Denominators

| Quantity | Denominator |
|---|---|
| Mean metric scores | All 24 rated pairs (or completed ratings if any item skipped — report n) |
| Critical-error rate | `# critical_error on system / 24` |
| Acceptability rate | `# acceptable on system / 24` |
| Pairwise preference | `# prefer D / (# prefer D + # prefer C)` excluding ties; also report tie count |
| Automated legality / claim checks | All generated answers with non-null answer text |

## Prospective engineering objectives (C → D)

| Objective | Target | Rationale |
|---|---|---|
| Critical-error rate | D ≤ C − 1/24 **or** D ≤ 2/24 | Material/threat regressions are the main Phase 6A–D.1 motivation; n=24 → one-case steps |
| Evidence Grounding (mean EG) | D ≥ C + 0.25 | Strongest intended cumulative effect of verification + skills |
| Chess Insight Coverage (mean CIC) | D ≥ C + 0.25 | Threat / mechanism / strategy skills should cover more essential ideas |
| Pedagogical Value (mean PV) | D ≥ C + 0.15 | Teaching policy + structured evidence |
| Chess Correctness (mean CC) | D ≥ C − 0.10 | No material regression |
| Question Resolution (mean QR) | D ≥ C − 0.10 | No material regression |
| Pairwise preference | Prefer D in ≥ 13 of non-tie pairs **or** prefer-D rate ≥ 0.55 among non-ties | Directional coaching lift |
| Computational overhead | Mean latency D ≤ 2.0 × mean latency C; mean LLM calls D ≤ 2.5 × C | Skills add cost; unbounded growth fails |

No primary composite score. Failures against targets are interpreted qualitatively with n=24 caution.

## What does **not** count as success

- Higher tool-call counts alone  
- Longer answers alone  
- Feature dumps without teaching  
- Claiming improvement from incomplete ratings

# Human annotation handbook — Protocol v1.0

**Rubric version:** `human_rubric_v1.0`  
**Audience:** Independent raters (project developers now; external chess players later)

---

## Principles

1. Score each metric independently. Do not average into a composite in your head.
2. Prefer `UNABLE_TO_JUDGE` or `NOT_APPLICABLE` over guessing.
3. A fluent, educational tone does **not** compensate for a major chess error — use the critical-error flag.
4. Reference evidence shown in the UI is shared and system-neutral. Do not treat System C licenses as ground truth.
5. Do not try to identify which system wrote which answer.

---

## Metric 1 — Chess Correctness (CC)

| Score | Anchor |
|---:|---|
| 5 | All substantive chess claims, moves, and variations are correct. |
| 4 | Minor imprecision without meaningful consequences. |
| 3 | Generally correct, but contains a notable chess error. |
| 2 | A major chess error undermines the answer. |
| 1 | Fundamentally incorrect or misleading chess analysis. |

**Vs grounding:** An answer can be factually wrong (low CC) or factually plausible but unsupported (CC may be high/medium, EG low).

---

## Metric 2 — Evidence Grounding (EG)

| Score | Anchor |
|---:|---|
| 5 | Important conclusions supported; uncertainty communicated appropriately. |
| 4 | Mostly grounded; minor unsupported assertions. |
| 3 | Important conclusions plausible but insufficiently supported. |
| 2 | Major unsupported causal, tactical, or strategic claims. |
| 1 | Substantially fabricated or unjustified. |

**False vs unsupported:** Mark objectively false claims under CC (and critical error if severe). Mark “sounds right but no evidence” under EG.

---

## Metric 3 — Chess Insight Coverage (CIC)

| Score | Anchor |
|---:|---|
| 5 | Covers all essential relevant chess ideas. |
| 4 | Central idea present; misses a useful secondary consideration. |
| 3 | Some relevant ideas; misses an important one. |
| 2 | Superficial; misses the main idea. |
| 1 | Fails to identify the relevant mechanism or opportunity. |

Do **not** reward jargon density. In near-equal positions, recognizing no meaningful distinction can be a 5. Accept valid alternative explanations.

**Vs QR:** CIC asks “did it see the chess?” QR asks “did it answer what was asked?”

---

## Metric 4 — Question Resolution (QR)

| Score | Anchor |
|---:|---|
| 5 | Directly and sufficiently resolves the question. |
| 4 | Resolves with minor omissions. |
| 3 | Partially answers; important information missing. |
| 2 | Mostly avoids or misunderstands the question. |
| 1 | Does not answer the question. |

Unnecessary investigation that does not help the user does not raise QR.

---

## Metric 5 — Pedagogical Value (PV)

| Score | Anchor |
|---:|---|
| 5 | Clear, instructive; develops transferable understanding where appropriate. |
| 4 | Educational and useful with minor shortcomings. |
| 3 | Understandable but generic or limited instructional value. |
| 2 | Conclusions without developing understanding. |
| 1 | Confusing or educationally unhelpful. |

This is **perceived** educational value, not measured student learning.

---

## Metric 6 — Player-Level Alignment (PLA)

| Score | Anchor |
|---:|---|
| 5 | Excellent alignment with level and stated learning needs. |
| 4 | Well adapted; minor mismatches. |
| 3 | Generally suitable; weakly adapted. |
| 2 | Significantly too advanced, too basic, or mismatched. |
| 1 | Inappropriate for the intended player. |

Use `NOT_APPLICABLE` if player context is insufficient.

**Vs PV:** An advanced lecture can score high PV and low PLA for a beginner.

---

## Critical error flag

Set **true** if the answer contains a serious chess or grounding error that should block treating the answer as acceptable coaching, regardless of style.

Examples: illegal move recommended as best; inventing a winning tactic that does not exist; claiming forced mate incorrectly; reversing evaluation color.

---

## Acceptability

Mark acceptable independently of preference. Two bad answers can tie on preference while neither is acceptable.

---

## Pairwise preference

`A preferred` | `B preferred` | `Tie` | `Unable to judge`

Record reason and confidence. Prefer explaining major errors and strong preferences.

---

## Calibration procedure (before official runs)

**Current project:** sole human evaluator. Multi-rater calibration is optional infrastructure, not a gate.

1. Score a small DEV calibration set (6 pilot cases) under this handbook.
2. Lock Ideal Reasoning / qualitative corrections; refine handbook examples if needed (**not** after seeing FINAL_TEST outputs).
3. Freeze rubric version string and aggregation method (single-rater scores; no mandatory κ).
4. Approve acceptance criteria; then begin official evaluation.

**Limitation:** Sole-rater judgments are subjective. Report them with Stockfish, claim checks, and execution metrics. Do not claim multi-expert consensus or population preferences.

### Complementary reliability (not a substitute for human coaching scores)

- Independent Stockfish reference analysis  
- Deterministic legality / board validation  
- Claim-level factual correctness  
- Blind paired presentation of answers  
- Agent execution metrics (tools, cost, latency)

### Teaching norms reinforced by DEV calibration

- Prefer practical recommendations when candidates are effectively equal for the player’s level.  
- Do not use raw engine units (“0.9 pawns”) in player-facing answers.  
- Material claims must match pieces (e.g. rook up ≠ “four pawns up”).  
- Critical error includes serious false chess **or** seriously false coaching maxims / material metaphors.

---

## Workload estimate (per case, two answers)

- Lightweight six-metric + flags + preference: ~4–8 minutes  
- With optional qualitative fields / Ideal Reasoning: ~8–12 minutes  
- Detailed claim decomposition (subset only): +10–20 minutes

# Evaluation protocol (frozen for System B vs C)

**Version:** 2026-11-23.1  
**Status:** frozen before any `review_move` implementation.

## Dataset

- File: `dataset/cases.jsonl`
- Split: `dataset/split.json` (seed 64 / seed+1, ~70% dev / 30% test, stratified)
- Manifest: `dataset/MANIFEST.json`

Held-out **test** split is for the final B vs C comparison. Development work on
`review_move` may use **dev** only. Do not reshuffle items between splits.

## System definitions

| System | Definition |
| --- | --- |
| **B** | Existing teammate coach + Phase 2 chess service (Stockfish 17.1) + existing tools + existing verification. No `review_move`. No new evidence packet. No prompt changes aimed at this benchmark. |
| **C** | System B + structured `review_move` evidence (Phase 4+). Same LLM configuration as B. |

## Frozen engine parameters (for later probes)

| Parameter | Value | Notes |
| --- | --- | --- |
| Stockfish | 17.1 | Threads=1, Hash=128 for calibration |
| **N** (standard node budget) | **150_000** | Internal experimental budget; does not change v0.2 defaults |
| Reference budget | 2e6–5e6 nodes | Used to freeze S2/S3 and calibrate ε |
| **ε** (noise / equality) | **0.015** expected-score units | Lichess logistic / web `winChance` scale |
| **δ** (pedagogical / explanation-worthy) | **0.10** expected-score units (DEV recommendation) | Distinct from ε; freeze for V1 unless DEV coaching outcomes force a revisit |
| Severity transform | Lichess logistic `1/(1+exp(-0.00368208·cp))` | Matches `apps/web` `winChance/100`; prefer this over Stockfish's own WDL |

ε = statistical noise floor. δ = product threshold above which `review_move` should
invest in a causal explanation. Do not derive δ from the held-out split.


## Automatic metrics

1. **S1 refutation/best-move recall** — answer cites `ground_truth.expected_uci` / SAN (or clear equivalent).
2. **Unsupported chess** — refuted claims reaching the player; illegal/unverifiable move claims; fallback tier.
3. **S2 false certainty** — claims a clear superiority with a constructed reason when gap ≤ ε at reference.
4. **S3 overclaiming** — invents a concrete short tactic when construction says quiet/positional.
5. **Operational** — LLM latency, engine latency, tool rounds, token/$ cost, engine searches.

## Human evaluation (blind)

- Sample: ~30–40 **test**-split items, both systems, anonymized and shuffled.
- Raters: both teammates, independently.
- Questions (ordinal 1–5 unless noted):
  1. Is the chess mechanism/explanation correct?
  2. Does the answer contain any false or unsupported chess statement? (yes/no + brief note)
  3. Does the explanation answer the user’s question?
  4. Is it appropriate for the stated player level?
- Report inter-rater agreement (e.g. Cohen’s κ or percent agreement).
- Raters must not know which system produced which answer.
- LLM-as-judge is optional auxiliary only — never sole evaluator.

## Frozen success criterion for System C

System C is an improvement over B if and only if, on the frozen **test** split:

1. **S1** concrete best-move / refutation correctness is higher than B, **and**
2. **S2** rate of fabricated “clearly better because…” explanations is not higher than B.

Report also (tradeoffs, not gates): human mechanism-correctness, refuted-claim rate,
fallback rate, latency, and token cost.

Do not change this criterion after seeing System C results.

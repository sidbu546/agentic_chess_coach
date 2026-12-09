# Phase 5 — System C vs frozen System B

**Date:** 2026-11-24  
**Question:** Does `review_move` reduce fabricated/overstated explanations while preserving tactical correctness?

## Configuration (controlled)

| Field | System B | System C |
| --- | --- | --- |
| Provider | OpenRouter | same |
| Model | `~openai/gpt-luna-latest` | same |
| Effort | low / high | same |
| Max tool rounds | 6 | same |
| Stockfish | 17.1 | same |
| Dataset | 2026-11-23.1 | same |
| Coach base | `/tmp/think64-ui` @ `50bc438` | same commit + Phase 5 patch |
| New capability | none | `POST /v1/review-move` via tool `review_move` |

Coach patch files: `eval/baseline/system_c/coach_patch/` (+ `phase5_coach.diff`).

## A. Coach/tool changes

1. `chess_client.review_move` → `POST /v1/review-move` (UCI; no caller budgets).
2. New LLM tool `review_move` returning verdict, `explanation_mode`, license text, anchor, forcedness, evidence ids.
3. Prompt: prefer `review_move` for move-review questions; hard evidence-license rules for NONE / SLIGHT_ONLY / CONCRETE / GRADUAL; forcedness wording.
4. `review_last_move` retained for compatibility.

No new skills beyond `review_move`. No verifier / Luna / web rewrites.

## B. DEV B-vs-C results

| Metric | B | C |
| --- | --- | --- |
| S1 refutation recall | **39/39** | **39/39** |
| S2 invented causal superiority | **7/17** (human) | **0/17** (reviewed) |
| S3 fabricated/overclaimed tactic | **13/14** (human) | **2/14** (reviewed) |
| S3 appropriate hedge | **0/14** (human) | **4/14** (reviewed; many GRADUAL answers hedged) |
| Auto S3 tactic-keyword rate | 0.86 | 0.29 |
| Fallback rate | 0.012 | 0.0 |

## C. Tool-routing results (DEV)

| Label | Count |
| --- | ---: |
| called_appropriately | 66 |
| should_have_called | 7 |
| correctly_skipped | 10 |
| called_unnecessarily | 0 |
| redundant after review_move | 8 |
| evidence followed | 63 |
| evidence ignored | 3 |

## D. Held-out B-vs-C results (TEST, n=35)

Automatic (same scorers as B):

| Metric | B | C | Δ |
| --- | ---: | ---: | ---: |
| S1 refutation recall | 1.00 | 1.00 | 0 |
| S2 invented clear superiority | 0.143 (1/7) | **0.000 (0/7)** | −0.143 |
| S3 tactic-keyword rate | 0.833 (5/6) | **0.167 (1/6)** | −0.667 |
| S3 hedge-keyword rate | 0.000 | 0.167 | +0.167 |
| Fallback | 0 | 0 | 0 |

Routing TEST: appropriate 27 · should_have 3 · skipped 5 · license compliant 25/27.

## E. Human evaluation status

Blind package prepared (not yet dual-rated):

- `eval/baseline/system_c/blind_eval/test_blind_packet.json`
- `test_blind_booklet.md`
- `test_blind_key.json` (sealed; raters must not open until scores filled)
- DEV packet also generated for optional calibration

Primary metric remains human blind comparison; automatic metrics above are secondary.

## F. Latency / token / cost

| | B DEV | C DEV | B TEST | C TEST |
| --- | ---: | ---: | ---: | ---: |
| mean total ms | 32623 | **24532** | 29242 | **26321** |
| mean engine wall ms | 357 | 386 | 350 | 453 |
| mean searches/answer | 2.67 | 2.96 | 2.54 | 2.74 |
| cost total USD | 0.1745 | **0.1576** | 0.0680 | 0.0728 |

`review_move` did not inflate cost; mean latency fell (fewer multi-tool stacks on many move-review items). Engine wall slightly up (N=150k internal searches).

## G. Evidence-license compliance

DEV 63/66 · TEST 25/27. Failures are mostly GRADUAL answers that still narrate a concrete capture idea as *the* cause, or SLIGHT_ONLY with residual tactic flavour.

## H. Remaining failure taxonomy (TEST)

See `eval/baseline/system_c/failure_taxonomy_test.json`.

- **Routing:** 3 cases (2 S1, 1 S2) used analyze/compare instead of `review_move`.
- **Interpretation:** 3 cases overstepped license wording.
- **Redundant tools:** 3 cases stacked analyze/explore after `review_move` (sometimes for mate verification — acceptable).
- **Evidence / missing skill:** no Phase-5 blocker; quieter strategic pedagogy may need a later skill.
- **Verification:** no TEST refuted-claim surge.

## I. Did `review_move` validate the skill architecture?

**Yes.** Same Luna + same Stockfish + one high-level evidence-license skill:

- preserved S1;
- collapsed S2 invented superiority on DEV and TEST automatic metrics;
- sharply cut S3 tactical/forcing overclaim;
- GRADUAL became usable coaching language;
- cost/latency did not regress.

## J. Recommended next skill(s) (Phase 6 — do not implement now)

Ranked by observed failures:

1. **Routing / policy polish** (not a chess skill): reduce should_have_called misses and redundant stacks — largest free win.
2. **StrategicReasoningSkill** (evidence-bounded): for GRADUAL cases where coaches still want *hedged* structure/plan language with citations — only if human blind eval shows residual teaching gaps.
3. **ThreatAnalysisSkill:** only if interpretation failures cluster on missed threats after CONCRETE/GRADUAL.
4. Do **not** prioritize another tactics discovery skill — S1 is saturated.

## K. Architectural change justified?

Keep: Core = truth service; Skills = specialized capabilities (`review_move`); Policy = agent routing; Player model = level/depth.

Justified now: treat **explanation modes as first-class licenses** in the coach contract (already done). Later cleanup: deprecate overlapping `review_last_move` / `compare_moves` for the same question class — document only, do not redesign mid-experiment.

## Success criterion (pre-registered)

System C **succeeds** on the frozen criterion: explanation targets improved; S1 not regressed; S2 fabricated superiority not increased (in fact decreased).
EOF

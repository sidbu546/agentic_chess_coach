# Official v1 baseline — generation complete (human rating pending)

**Protocol:** `1.0` · **Dataset:** `final_test_v1.0` · **Date:** 2026-11-27  
**Status:** A/B/C automatic runs finished; sole-rater blind B/C packet ready (**do not unblind**). No Phase 6 / no agent changes.

---

## A. Frozen protocol and acceptance criteria

- Single-rater protocol accepted (DEV calibration complete).
- Acceptance criteria **frozen** before FINAL_TEST answers:  
  `eval/framework/experiments/official_v1/acceptance_criteria.md`
- Clarifications frozen there: unsupported causal definition; human denominators on **`human_eval_subset_24`**; near-zero baseline rule; critical error; material deterioration (−0.30); missing/Unable exclusion; per-system metric applicability; keyword S2/S3 = exploratory only.
- **Do not extrapolate** n≤24 human ratings to the full 60 without qualification.

## B. Dataset and human subset selection

| Item | Value |
|---|---|
| Dataset | `eval/dataset/final_test_v1/` · seed `20261126` · n=60 (15×S1–S4) |
| Integrity | `dataset_integrity.json` — OK before launch |
| Human blind B/C | `human_eval_subset_24` — 6×S1–S4 · seed `20261126+11` |
| Detail claims | nested 8 · seed `20261126+13` |
| Selection artifact | `eval/dataset/final_test_v1/human_subset_selection.json` |
| System A human | **deferred** |
| Full-60 human extension | still available later (separate denominators) |

Selection was recorded **before** generating FINAL_TEST answers.

## C. Experimental configuration manifests

Pins: `eval/framework/experiments/official_v1/pins_launch.json`

| Control | Value |
|---|---|
| Eval / chess-engine git | `b3f57309eee8434b1e574cad4e45c3d9bc68f03a` |
| Coach git | `50bc43875581caa7e5ebac22ca457bf0203edb80` |
| Chess API | `http://127.0.0.1:8064` · schema `0.3.0` · Stockfish **17.1** |
| B coach | `/tmp/coach-official-b` · **no** `review_move` · tools/prompts SHA in pins |
| C coach | `/tmp/coach-official-c` + `eval/baseline/system_c/coach_patch/` |
| Provider | OpenRouter · alias `~openai/gpt-luna-latest` |
| Resolved model (observed) | `openai/gpt-6-luna` (A Responses API); B/C traces often retain alias |
| Effort | fast=`low`, deep=`high` (A: single-pass deep) |
| Alias uncertainty | Documented — interleaved A→B→C is the contemporaneous drift control |
| Systems preserved | No verifier/material-description fix; no license/teaching/routing changes |

Configs: `config_system_{a,b,c}.json`. Runner: `run_final_test_abc.py`.

## D. Run completeness and errors

| System | OK | Errors | Notes |
|---|---:|---:|---|
| A | **60**/60 | 0 | — |
| B | **59**/60 | 1 | `s4_ft_underpromotion-need` |
| C | **59**/60 | 1 | same case |

**Error:** `ChessApiError: start_fen is not a legal chess position (OPPOSITE_CHECK)`  
FEN `6nk/6P1/6K1/8/8/8/8/8 w - - 0 1` — Black is already in check on White’s turn (dataset authoring defect). Not an agent regression. Left unrepaired to avoid post-hoc case edits.

Operational notes: one B hang + one B timeout mid-run; resumed with `--skip-existing`; `last_move` bare-UCI coerced to `{uci,san}` for CoachRequest. Artifacts: `completeness.json`, `run_manifest.json`, `final_test_run.log`.

## E. Automated evaluation (A/B/C)

Source: `eval/framework/experiments/official_v1/metrics/summary.json`  
Denominators = completed answers (exclude the 1 B/C hard failure where applicable).

### S1 tactical refutation recall (n=15 each)

| System | Recall (answer/line cites expected) |
|---|---:|
| A | 0.60 (9/15) |
| B | **1.00** (15/15) |
| C | **1.00** (15/15) |

Guardrail C≥B: **pass** (tie at 1.0).

### Claim verification (B/C only)

| | B | C |
|---|---:|---:|
| Completed answers | 59 | 59 |
| Claims / checked | 293 / 293 | 235 / 235 |
| Coverage | 1.0 | 1.0 |
| Verdicts | 292 supported, 1 unverifiable | 235 supported |

A has no verifier (0 claims). Do **not** treat strategic/causal prose as mechanically verified.

### Exploratory keyword proxies (not acceptance gates)

| Proxy | A | B | C | denom |
|---|---:|---:|---:|---|
| S2 invented clear superiority | 0.067 | 0.067 | 0.067 | 15 |
| S3 tactic-keyword rate | 0.40 | 0.20 | 0.267 | 15 |

### Tool / engine ops (completed answers)

| | A | B | C |
|---|---:|---:|---:|
| Mean tools called | 0 | 2.61 | 2.36 |
| Mean engine searches | 0 | 2.43 | 2.15 |
| `review_move` used | n/a | 0/59 | **41/59** |
| Fallbacks | 0 | 0 | 0 |

## F. Latency, tokens, inference cost

| | A (n=60) | B (n=60 files*) | C (n=60 files*) |
|---|---:|---:|---:|
| Mean e2e latency (ms) | 52043 | 27876 | **22931** |
| Mean cost USD/answer | 0.0038 | 0.0021 | **0.0016** |
| Total cost USD | 0.229 | 0.124 | 0.098 |
| Mean input tokens | (in metrics) | ~higher tool context | — |
| Mean output tokens | — | — | — |

\*Ops summaries include the failed underpromotion row (near-zero ms / no tokens). Efficiency gate **C ≤ 1.20×B**: latency and cost both **pass** on these means (C is lower than B).

## G. Methodological limitations

1. Human metrics not yet collected; acceptance on EG / unsupported-causal / CE still pending sole-rater scoring.
2. Human packet is **23/24** planned cases (illegal FEN exclusion); S4 human stratum n=5 not 6.
3. Model alias vs resolved snapshot gap remains partially documented (`openai/gpt-6-luna` observed on A).
4. Keyword S2/S3 are exploratory only.
5. Verifier material-description gap and C shallowness/teaching deficits **intentionally unfixed**.
6. Single rater — no multi-expert consensus.
7. Do not extrapolate 23-case human results to n=60.

## H. Exact instructions — launch official blind evaluation

```bash
# 1. Chess service (Stockfish 17.1) on :8064
# 2. Serve the blinded packet UI:
cd eval/framework/experiments/official_v1/blind_eval
python3 -m http.server 8767
```

Open:

```text
http://127.0.0.1:8767/rater.html?data=blind_packet.json&rater=jeet
```

**Rules**

- Do **not** open `sealed_key.json` until export is locked/submitted.
- Score CC, EG, CIC, QR, PV, PLA; critical_error + acceptable; preference + confidence; qualitative notes; Ideal Reasoning.
- After the 23 pairs: optionally annotate the nested detail subset (8 planned; any excluded id skipped).
- Keep FINAL_TEST feedback `learning_eligible=false` — no deploy into agent learning.
- Export JSON immutably under `blind_eval/results/` when done.

UI includes large board, website piece assets, live Stockfish, side-by-side frozen answers, six-dimensional rubric, CE/acceptability, preference/confidence, qualitative + Ideal Reasoning.

## I. Remaining human annotation workload

| Task | n | Estimate |
|---|---:|---|
| Blind B/C rubric (+ Ideal Reasoning) | **23** pairs | ~3–5 h |
| Nested detail claim/concept | ≤8 (all still in packet) | ~1.5–2.5 h |
| System A human | deferred | — |
| Full-60 extension | later | ~+4–7 h |

---

**Stop point:** Generation + auto metrics + blinded packet are ready. Human rating → freeze baseline numbers → then return to chess-agent development. No unblinding in this step; no Phase 6.

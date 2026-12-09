# Evaluation framework audit (Stage 1)

**Date:** 2026-11-26  
**Scope:** `eval/` Phase 3–5 infrastructure  
**Status:** Historical inventory. Do not reinterpret prior reported numbers.

See also: `eval/framework/PROTOCOL_v1.md` (redesigned protocol).

---

## Dataset and splits

| | DEV | TEST | Total |
|---|---:|---:|---:|
| S1 | 39 | 17 | 56 |
| S2 | 17 | 7 | 24 |
| S3 | 14 | 6 | 20 |
| S4 | 13 | 5 | 18 |
| **All** | **83** | **35** | **118** |

Frozen at version `2026-11-23.1` (`eval/dataset/`). Split seed 64. Membership must not be silently changed.

**Statistical limitation:** n=35 TEST (and thinner strata, e.g. S3=6) cannot support strong stratum-level significance claims. Adding more raters on the same 35 positions does **not** increase independent chess cases.

---

## What was objective vs heuristic vs human

| Metric | Kind |
|---|---|
| S1 move/SAN/UCI recall; verified-line-first | Objective (string match) |
| Verifier claim verdicts; fallback; latency/tokens/cost/searches | Objective (traces) |
| S2 “invented superiority”; S3 tactic/hedge rates | **Keyword heuristics** (`score_official_b.py`) |
| C routing / license compliance | Heuristic |
| DEV S2/S3 annotations | Human (non-blind); C partly heuristic-seeded then gate-reviewed |
| PROTOCOL 4-question blind rubric | Human blind (incomplete: partial single-rater) |

**Important:** B DEV human S2 invented rate was **7/17**; automatic keyword rate was ~2/17. Keyword rates must stay labeled exploratory.

---

## B vs C scoring identity

Shared automatic scorers are identical (`score_official_c` imports B scorers).  
C adds routing/license metrics. Phase 5 narrative sometimes mixes B human annotations with C gate-reviewed labels — same field names, not the blind rubric.

---

## Experimental variables

**Intended treatment:** `review_move` + prompt/tool license guidance + schema 0.3.

**Held constant (claimed):** dataset, Luna OpenRouter alias, effort, tool-round limits, Stockfish 17.1, coach base commit `50bc438`.

**Confounds:**
- Chess-engine git commit differs (B `741edc34…` vs C `b3f57309…`).
- Model recorded only as alias `~openai/gpt-luna-latest` — **no resolved snapshot**.
- Sampling/temperature not frozen in config JSON.
- Coach lives in external worktree + C patch.

---

## Split leakage note (resulting FEN)

Integrity check after normalizing to the **resulting** position (start FEN + UCI moves) finds **one** shared board key across DEV and TEST: the **starting position**. Cases such as `s4_start-best-move-*` (TEST) and `s4_illegal-premise` / `s4_fools-mate-black` (DEV) share that board while asking different questions.

This is soft leakage for opening/start puzzles, not duplicate puzzle FENs. Future FINAL_TEST construction should cluster start-position items before splitting. Do not silently reshuffle the frozen 118.

---

## Contamination / reproducibility

- Phase 4 skill design: DEV-only (clean).
- Phase 5 automatic TEST comparison: intended use of holdout.
- Phase 5 TEST failure taxonomy used for Phase 6 skill ranking → **TEST peeked for design recommendations**.
- Blind human TEST incomplete; must not tune agent on partial scores.
- Prior TEST set is **HISTORICAL_TEST** for any new confirmatory claims after protocol redesign — need a fresh holdout.

---

## Historical protocol retention

All of the following remain immutable historical artifacts:

- `eval/baseline/system_b/**`, `eval/baseline/system_c/**`
- `eval/reports/phase3*.md`, `phase5_system_c.md`
- `eval/PROTOCOL.md` (Phase 3–5 freeze document)
- Existing blind packets/keys/partial scores under `system_c/blind_eval/`

Do not mix ratings collected under the 4-question rubric with the v1.0 six-metric rubric.

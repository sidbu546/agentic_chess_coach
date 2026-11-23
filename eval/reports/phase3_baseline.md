# Phase 3 baseline report

**Status:** infrastructure + calibration complete; official System B LLM scores **pending** (no `OPENAI_API_KEY` / coach not on this branch).  
**Dataset version:** 2026-11-23.1  
**Date:** 2026-11-23  
**Branch context:** `jitarth/phase1-rules-service` after Phase 1 (`797c553`) and Phase 2 (`bf126de`).

---

## Environment

| Item | Value |
| --- | --- |
| Hardware | Apple M4 Pro (arm64) |
| OS | macOS Darwin 25.5.0 |
| Stockfish | 17.1 (`stockfish-macos-m1-apple-silicon`), Threads=1, Hash=128 for calibration |
| Python | 3.14.2 (chess-engine `.venv`) |
| Chess service | Phase 2 `chess_service` on `:8064`, schema 0.2.0 |
| LLM | **Not run** — `OPENAI_API_KEY` absent; `services/coach` not present on this branch (README stub only) |

---

## Dataset

| Stratum | Count | Role |
| --- | --- | --- |
| S1 tactical | 56 | Lichess puzzles (CC0); expected first solution UCI |
| S2 near-equal | 24 | Constructed; top-2 gap ≤ 0.03 at 2M nodes |
| S3 quiet / positional | 20 | Constructed; large gap, no short material tactic; human-evaluable GT |
| S4 teammate regression | 18 | Imported from teammate `cases.yaml` semantics |
| **Total** | **118** | |

Construction: `dataset/BUILD.md`. Cases: `dataset/cases.jsonl`.

### Development / test split

- Seed **64** (sampling) / **65** (per-stratum shuffle)
- **dev 83** / **test 35** (~70/30 stratified)
- File: `dataset/split.json`
- Held-out **test** is frozen for final B vs C; Phase 4 development may use **dev** only

| | S1 | S2 | S3 | S4 |
| --- | --- | --- | --- | --- |
| test | 17 | 7 | 6 | 5 |
| dev | 39 | 17 | 14 | 13 |

S5 (threats) omitted — would require new coach functionality.

---

## Engine calibration (node budget N)

Candidate budgets on S1 (56 puzzles), Stockfish 17.1:

| Nodes | S1 solve rate | mean ms | p95 ms |
| --- | --- | --- | --- |
| 50_000 | 1.00 | 25 | 42 |
| **150_000** | **1.00** | **70** | **124** |
| 400_000 | 1.00 | 181 | 328 |
| 1_000_000 | 1.00 | 446 | 795 |
| 5_000_000 (ref) | 1.00 | 2150 | 3935 |

**Selected N = 150_000.**

Rationale: S1 is saturated at every budget (Lichess “only move” puzzles), so the automatic “smallest N with solve≈1” pick (50k) under-serves quieter MultiPV comparisons. 150k keeps latency ~70 ms mean on S1 while improving ordering stability for ε calibration (see supplement). This is an **internal experimental** budget; OpenAPI v0.2 defaults are unchanged.

Artifacts: `calibration/results/calibration_summary.json`, `epsilon_supplement.json`.

---

## Node-budget stability

Local repeats (Threads=1, Hash=128, same binary):

- At 50k nodes, 5 repeats on representative tactical + quiet FENs: **best-move agreement 1.0**; scores and PVs matched within measurement noise; reported nodes matched the limit.
- Verdict-level results (best move, mate vs cp, large ordering gaps) are stable enough for this project on a single machine/architecture.
- **Do not assume** bit-for-bit identical MultiPV lines or exact cp across different CPU arches / Stockfish builds. Cross-architecture CI comparison was not available in this run; treat cross-machine PV identity as unproven.

---

## Epsilon calibration

**Method:** For sampled positions, compare top-move ordering/gaps at budget N vs a stronger reference (5M primary; 2M supplement). Measure how often a gap ≥ ε at N preserves the same top move at reference. Metric: Lichess expected-score (logistic matching web `winChance`).

Primary curve (N=50k vs 5M; first ≥95%):

| ε (expected) | n | preserve rate |
| --- | --- | --- |
| 0.005 | 90 | 0.900 |
| 0.010 | 77 | 0.935 |
| **0.015** | **74** | **0.960** |
| 0.020 | 73 | 0.959 |
| 0.080 | 62 | 1.000 |

Supplement at **N=150k** vs 2M: ε=0.010 → 98.6%; **ε=0.015 → 100%**.

**Selected ε = 0.015** expected-score units.

Raw Stockfish cp/mate retained in calibration scripts; contract loss metrics unchanged.

---

## Severity transform

| Transform | Finding |
| --- | --- |
| Web `winChance/100` logistic `1/(1+exp(-0.00368208·cp))` | Matches intended human-facing scale |
| `python-chess` WDL `model=lichess` | Agrees within ~0.001 on common cp; larger diffs at extreme cps from integer WDL bins |
| Mate | Web maps to 100/0; calibration uses ±10000 cp on logistic |

**Recommendation for later `review_move`:** use the **explicit Lichess logistic** (same as apps/web). Do **not** change v0.2 contract semantics in Phase 3.

Around equal / moderate / large advantages the logistic is smooth and saturates sensibly; mate should be handled as a separate categorical case when presenting severity.

---

## System B configuration

Defined in `baseline/SYSTEM_B.md`:

- Teammate coach + Phase 2 chess service + Stockfish 17.1
- Existing tools and `/v1/verify` only
- **No** `review_move`, probes, prompt tuning for this benchmark
- Intended LLM: OpenAI-compatible adapter, model pair `gpt-6.1-sol` (freeze SHA of `coach/prompts.py` at run time)

### What was run here

| Check | Result |
| --- | --- |
| Chess service health | ok, Stockfish 17.1 |
| S1 engine ceiling via `/v1/analyze` (depth 16) | **56/56** best = expected UCI |
| Official coach+LLM baseline | **Pending** — no API key; coach package absent on branch |

Harness: `baseline/run_system_b.py`. Export for teammate runner: `baseline/cases_test_for_coach.yaml` (35 test items).

---

## System B results (automatic / operational)

### Automatic (engine ceiling only)

- **S1 tactical solve (engine, not LLM):** 56/56 (100%)
- LLM refutation recall, unsupported claims, S2 false certainty, S3 overclaiming: **not measured** (awaiting real model)

### Operational

- Engine-only S1 analyze latencies: typically tens of ms (see `baseline/results/engine_s1_ceiling.json`)
- LLM latency / tool rounds / tokens / fallback rate: **n/a until official B run**

### Known failure modes (inferred for Phase 4; not from LLM B run)

Without LLM transcripts we cannot score coach failures. Calibration and stratum design imply the failure modes System C must target:

1. **S2 invention** — inventing a forcing reason when top-2 gap ≤ ε.
2. **S3 overclaiming** — inventing a short tactic for a quiet gap.
3. **Missed concrete refutation** — knowing a tactic exists (engine ceiling 100%) but the LLM failing to surface the correct UCI/SAN.
4. **Unverified engine prose** — claims that pass neither `/v1/verify` nor deterministic move checks.

---

## Human evaluation status

Protocol frozen in `PROTOCOL.md` (~30–40 blind test-split pairs, two raters, ordinal questions, inter-rater agreement).  
**No human ratings collected in Phase 3** (no System B answers yet).

---

## Frozen System C success criterion

On the frozen **test** split, System C improves over B **iff**:

1. **S1** concrete best-move / refutation correctness is **higher** than B, **and**
2. **S2** rate of fabricated “clearly better because…” explanations is **not higher** than B.

Also report (not gates): human mechanism correctness, refuted-claim rate, fallback rate, latency, token cost.

Do not change this criterion after seeing System C results.

---

## Integrity rules

- Do not silently edit `cases.jsonl`; bump version and document replacements.
- Keep held-out **test** untouched while implementing `review_move`.
- Scripted / mock LLM is **not** an official baseline.

---

## Phase 4 readiness

Phase 3 completion checklist:

1. Frozen versioned dataset — **yes**
2. Dev/test splits frozen — **yes**
3. N selected — **yes (150k)**
4. Stability measured — **yes (local)**
5. ε calibrated — **yes (0.015)**
6. Severity transform evaluated — **yes**
7. System B defined — **yes**
8. Coach run with real LLM — **pending** (harness ready)
9–10. Automatic + operational LLM metrics — **pending**
11. Human protocol frozen — **yes**
12. Success criteria frozen — **yes**
13. Baseline report committed — **this file**
14. No `review_move` — **confirmed**

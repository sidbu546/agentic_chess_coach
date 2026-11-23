# Phase 3B — Official System B baseline

**Status:** harness + ops probe + δ recommendation ready; **official LLM runs blocked** until `OPENAI_API_KEY` is provided locally.  
**Do not treat scripted coach answers as System B.**

Dataset integrity preserved: 118 cases / DEV 83 / TEST 35 / version `2026-11-23.1` — **unchanged**.

---

## A. System B configuration

See `eval/baseline/system_b/SYSTEM_B_CONFIG.md`.

| Item | Value |
| --- | --- |
| Coach | worktree `/tmp/think64-ui` @ `50bc438` (`siddhanth/person2-webapp-coach-llm-memory-eval`) |
| Chess service | Phase 2 Stockfish 17.1 on this branch (`1f5b7e7`) |
| Model | `~openai/gpt-luna-latest` fast+deep via OpenCode (`OPENAI_BASE_URL`); effort low/high; max tool rounds 6 |
| Tools | existing only (`analyze_position`, `compare_moves`, `explore_line`, `review_game`, `review_last_move`) |
| `review_move` | none |

Runner: `eval/baseline/run_official_b.py` + `eval/baseline/run_phase3b.sh`.

### How to finish the LLM baseline locally

```bash
# terminal 1 — chess service
export STOCKFISH_PATH=/Users/jeet/github/agentic_chess_coach/services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon
cd /Users/jeet/github/agentic_chess_coach/services/chess-engine
.venv/bin/python -m chess_service

# terminal 2 — official B via OpenCode (never commit the key)
export OPENAI_API_KEY='…'   # OpenCode Console API key
export OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1
export COACH_MODEL_FAST='~openai/gpt-luna-latest'
export COACH_MODEL_DEEP='~openai/gpt-luna-latest'
export COACH_ROOT=/tmp/think64-ui/services/coach
# if worktree missing:
#   cd /Users/jeet/github/agentic_chess_coach && git worktree add /tmp/think64-ui origin/siddhanth/person2-webapp-coach-llm-memory-eval

cd /Users/jeet/github/agentic_chess_coach
bash eval/baseline/run_phase3b.sh
```

The coach adapter already uses `AsyncOpenAI()`, which reads `OPENAI_API_KEY` and `OPENAI_BASE_URL` from the environment (default base URL remains `https://api.openai.com/v1`).

After the run:

1. Inspect `eval/baseline/system_b/raw/dev/*.json` only for failure analysis.
2. Score: already invoked by the shell script → `metrics/dev_metrics.json`.
3. Manually correct S2/S3 labels under `system_b/annotations/`.
4. Keep `raw/test/` frozen; **do not** mine it for Phase 4 design.

---

## B. DEV metrics by stratum

**Pending real LLM run.** Automatic scorer is ready (`score_official_b.py`):

- S1: refutation recall (answer/line SAN|UCI), verified-line-first recall, fallback, refuted claims  
- S2: heuristic stance → `equivalent|slight_preference|clearly_better|unclear` + invented-superiority rate  
- S3: tactic-keyword fabrication + hedge keywords (human override required)  
- S4: fallback / claim tallies (teammate checks can be re-run via exported YAML)

---

## C. Actual failure taxonomy

**Pending DEV LLM answers.** Template categories (fill counts after the run; drop unused):

| Category | Count | Example ids | Likely cause |
| --- | --- | --- | --- |
| Engine line available but coach misses refutation | | | Tool under-use / answer synthesis |
| Near-equal moves given invented explanation | | | No equality ε in coach loop |
| Correct facts, wrong causal link | | | No structured mechanism evidence |
| PV treated as forced | | | MultiPV/PV misread as unique |
| Engine preference overstated | | | No δ / ε separation |
| Fabricated short tactic on quiet gap (S3) | | | Prompt pressure to “explain why” |
| Unsupported move/square in prose | | | Verifier opt-in / claim coverage gap |
| Fallback degradation | | | Revision still refuted |
| Unnecessary tool loops / latency | | | Routing / max rounds |

---

## D. Representative DEV failures

**Pending.** After the run, paste 5–8 short excerpts from DEV only into this section (id + 2–3 sentence clip + category).

---

## E. Operational performance

### Coach depth path (System B behavior)

Measured per-answer when LLM run completes (`ops` block in `dev_metrics.json`): searches/answer, engine wall p50/p95, total latency, tokens/$.

### Provisional N=150k probe (does not change System B)

Sample of 40 DEV FENs, MultiPV=3, `limits.nodes=150000` against live Stockfish 17.1:

| Metric | Value |
| --- | --- |
| mean wall | **91 ms** |
| p50 | **91 ms** |
| p95 | **119 ms** |
| nodes | ~150k each |

**Conclusion:** freeze **N=150_000** for Phase 4 experiments. One-process serialization is fine at ~0.1 s/search; even 4–6 searches/answer stay under ~1 s engine time.

Artifact: `eval/baseline/system_b/metrics/n150k_ops_probe.json`.

---

## F. δ recommendation (DEV only)

Recall:

- **ε = 0.015** — statistical/noise: ordering below this is unreliable at N.  
- **δ** — pedagogical: above this, spend effort on a causal explanation.

DEV reference gaps (`ref_gap_expected` at 2M nodes):

| Stratum | n | gap range | notes |
| --- | --- | --- | --- |
| S2 | 17 | 0.000 – 0.028 | all &lt; 0.03 by construction |
| S3 | 14 | 0.111 – 0.697 | all ≥ 0.10 by construction |

Candidate δ and what it marks “explanation-worthy” on DEV constructed pairs:

| δ | S2 marked worthy | S3 marked worthy | Interpretation |
| --- | --- | --- | --- |
| 0.05 | 0/17 | 14/14 | Separates strata cleanly; still above ε×3 |
| 0.08 | 0/17 | 14/14 | Safer band above noise |
| **0.10** | **0/17** | **14/14** | Matches S3 construction + Lichess-ish “mistake” scale |
| 0.12 | 0/17 | 12/14 | Drops 2 milder S3 gaps |
| 0.15 | 0/17 | 9/14 | Too strict for our quiet-mistake set |

**Recommend δ = 0.10 expected-score units** for V1 `review_move` gating:

- below ε: treat as noise / do not claim an ordering;  
- ε…δ: allow “slight preference” without a forced causal story;  
- ≥ δ: invest in mechanism evidence.

Do **not** change the v0.2 contract. Revisit δ only with DEV coaching outcomes after the LLM baseline, not with held-out data.

---

## G. Held-out baseline status

Scripts will write `system_b/raw/test/` and `metrics/test_metrics.json` with the **same** config as DEV.  

**Rule:** store and freeze; **do not** use for taxonomy, δ tweaks, prompt changes, or `review_move` design.

Currently: **not run** (blocked on API key).

---

## H. Whether `review_move` remains the right first skill

**Provisional (pre-LLM), based on Phase 3A ceilings + stratum design:** yes — the engine already finds S1 answers (56/56); the open risk is explanation behavior on S2/S3 and surfacing the known line.  

**Final call must be reconfirmed from DEV LLM failure counts** after `run_phase3b.sh`. If DEV shows dominant failures outside comparison/refutation (e.g. verifier opt-in gaps or teaching-only issues), reconsider.

---

## I. Exact minimal Phase 4 scope (pending DEV confirmation)

Proposed **smallest V1** *hypothesis* (implement only after DEV taxonomy confirms):

1. **Move comparison** at budget N with ε/δ gates  
2. **Refutation / concrete anchor** when gap ≥ δ or tactics present  
3. Defer unless DEV demands: forcedness probe, transfer/counterfactual, full relational mechanism pack  

Stop before implementation until DEV metrics exist.

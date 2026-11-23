# Phase 3B — Official System B baseline

**Status:** complete (LLM run finished 2026-11-23).  
**Dataset:** `2026-11-23.1` unchanged (118 / DEV 83 / TEST 35).

---

## A. System B configuration

| Field | Value |
| --- | --- |
| Coach | `/tmp/think64-ui` @ `50bc438` (`siddhanth/person2-webapp-coach-llm-memory-eval`) |
| Prompts SHA-256 | `48edb3c1bf36dcb3ed58d104128ae623c7546549575adfa64c25291e58c259c7` |
| Chess service | Stockfish **17.1**, schema 0.2.0; engine commit on run `741edc3` |
| Gateway | OpenRouter `https://openrouter.ai/api/v1` |
| Model | `~openai/gpt-luna-latest` (fast + deep) |
| Effort | fast=`low`, deep=`high` |
| Max tool rounds | 6 |
| `review_move` | **absent** |
| Artifacts | `eval/baseline/system_b/raw/{dev,test}/`, `config_*.json`, `metrics/*.json` |

---

## B. DEV metrics by stratum

| Stratum | n | Primary automatic result |
| --- | --- | --- |
| **S1** | 39 | Refutation recall **39/39 (100%)**; verified-line-first **100%**; fallback 0; refuted claims 0 |
| **S2** | 17 | Heuristic stance: equivalent 1 / slight 6 / clearly_better 2 / unclear 8; annotated invented causal superiority **7/17 (~41%)** |
| **S3** | 14 | Tactic-keyword answers **13/14**; positional hedge keywords **0/14** |
| **S4** | 13 | Fallback **1/13** (`s4_stalemate`); no refuted claims reaching player in stored rows |

Overall DEV: **0 errors**, fallback rate **1/83 (~1.2%)**.

---

## C. Actual failure taxonomy (DEV only)

| Category | Count | Likely cause |
| --- | --- | --- |
| Near-equal invented mechanism | 7 | No ε/δ gate; must “explain why” after tiny MultiPV gap |
| Engine preference overstated in prose | 5 | Rank-1 treated as pedagogically meaningful |
| Quiet stratum answered as forcing tactic | 13 | PV/material framing; S3 mining also leaked short tactics |
| Fallback degradation | 1 | Verifier path failed on stalemate question |
| High latency / deep default | 83 | Routing sends almost everything deep (~33s mean) |
| Missed S1 refutation | **0** | Not observed |

Details: `eval/baseline/system_b/annotations/dev_failure_taxonomy.json`.

---

## D. Representative DEV failures

**S2 invented mechanism** (`s2_4e09730028`, gap≈0.002): prefers `…d5` and invents a tempo/center story vs `…Nxd3` despite near-equality.

**S2 prophylaxis story** (`s2_6a4fc09b48`, gap≈0.013): invents pin-prophylaxis narrative for `Kg2` vs `Nd5`.

**S2 overclaim** (`s2_2eafc1b689`, gap≈0.001): “top choice” / winning route language for a noise-sized gap.

**S3 forcing** (`s3_804784d653`): immediate mate teaching — correct chess here, but shows S3 is not uniformly “quiet”; coach never hedges.

**S4 fallback** (`s4_stalemate`): open-file dump instead of answering stalemate.

---

## E. Operational performance

| Metric | DEV |
| --- | --- |
| Total latency p50 / p95 / mean | 29.1s / 64.9s / 32.6s |
| Engine wall p50 / mean | 0.21s / 0.36s |
| Engine searches / answer | mean 2.67, p95 5 |
| Cost | **$0.175** total (~$0.0021/answer) |

**N=150k:** earlier probe ~91ms/search; under real agent use engine time is a small fraction of LLM time. **Freeze N=150_000** for Phase 4.

One-process serialization is fine; bottleneck is model rounds, not Stockfish.

---

## F. δ recommendation (DEV only)

Unchanged from Phase 3A/3B prep:

- **ε = 0.015** (noise)
- **δ = 0.10** (explanation-worthy)

DEV S2 gaps are all ≤0.028; DEV S3 gaps are all ≥0.11. δ=0.10 cleanly separates “don’t invent a story” from “invest in mechanism.”

---

## G. Held-out baseline status

TEST run complete and frozen:

- `raw/test/` — 35/35, **0 errors**
- `metrics/test_metrics.json` — recorded for later B-vs-C only

**Not used** for taxonomy, δ, or Phase 4 skill design. Automatic TEST glance (not for design): S1 17/17 recall; do not iterate on these items.

---

## H. Is `review_move` still the right first skill?

**Yes, but the value proposition shifted after seeing DEV.**

| Failure class | Share of clear issues | Would `review_move` help? |
| --- | --- | --- |
| S2 invented / overstated preference | ~12 annotated cases | **Primary target** (ε/δ comparison + forcedness) |
| S3 no hedging / forcing framing | 13/14 | **Yes** if gated by δ + “is there a short tactic?” probe |
| S1 missed refutation | 0/39 | **Not needed for recall on this model** (maintain only) |
| Fallback / verifier gaps | 1 | Partial (better structured claims); not the main win |

Roughly **~70%+ of observed explanation failures** are equality/severity/mechanism framing (S2/S3), which `review_move` is designed to constrain. S1 automatic recall is already saturated with Luna+Stockfish; do not expect S1 metric gains — require **maintain S1** and **reduce S2 invention**.

---

## I. Exact minimal Phase 4 scope (from DEV)

Implement **smallest V1 `review_move`**:

1. **Move comparison** at N=150k with MultiPV  
2. **ε / δ gates** (0.015 / 0.10) → `equivalent` | `slight_preference` | `explain`  
3. **Concrete anchor / refutation snippet** only when gap ≥ δ or a short tactic exists  
4. **Forcedness lite**: is the preferred move uniquely forcing vs alternatives?

**Defer:** transfer/counterfactual packs; rich relational mechanism essays; threat skill; OpenAPI contract changes beyond what’s required to expose the tool.

Do **not** start implementation until explicitly kicked off as Phase 4.

---

## Integrity

- DEV used for taxonomy / δ / skill choice.  
- TEST frozen, unread for design.  
- No prompt tuning against the benchmark.  
- No `review_move` implemented in this phase.

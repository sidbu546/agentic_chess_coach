# Phase 6 — Cumulative Agent Evaluation (System C vs System D) and Phase 6E Preparation

**Experiment ID:** `phase6_cumulative_cd_v1`  
**Status:** `HUMAN_EVALUATION_DEFERRED` (2026-12-08) — see `STATUS.md` and `eval/reports/phase6_cumulative_cleanup.md`  
**Branch (System D):** `jitarth/phase6d3-strategic-reasoning`  
**System D feature commit:** `79b5621`  
**System C coach commit:** `50bc438` + `eval/baseline/system_c/coach_patch/`  
**Constraint:** No production-agent changes; no answer regeneration; human blind lock not completed; Phase 6E not started.

Artifacts: `eval/framework/experiments/phase6_cumulative/`

---

## A. System C and System D definitions

### System C (frozen pre-Phase-6)

| Field | Value |
|---|---|
| Coach | git `50bc438` at `/tmp/coach-system-c-50bc438/services/coach` |
| Patch | `eval/baseline/system_c/coach_patch/` (`review_move` only) |
| Prompts / tools SHA | `c3a79d7…` / `87975a47…` (matches official pins) |
| Skills | ReviewMove + analyze/compare/explore/review_game — **no** Knowledge / Threat / Tactics / Strategy |
| Model | OpenRouter `~openai/gpt-luna-latest` |

Not approximated by disabling Phase 6 tools on System D.

Official A/B/C FINAL_TEST artifacts under `eval/framework/experiments/official_v1/` remain unchanged.

### System D (integrated Phase 6D.3)

Core+Stockfish, ReviewMove, 6A verification, 6B investigation policy, 6C Knowledge, 6D.1 Threat, 6D.2 Tactics, 6D.3 Strategy — all toggles on. Same model/provider/efforts as C.

Manifests: `config_system_c.json`, `config_system_d.json`.

---

## B. Frozen experimental protocol

- **Dataset:** 24 fresh cases (4×6 categories); role `CUMULATIVE_EVAL_HOLD`; `learning_eligible=false`
- **Human metrics:** CC, EG, CIC, QR, PV, PLA + critical_error + acceptable + preference + confidence + Ideal Reasoning
- **Sole rater:** Jeet
- **Acceptance:** `ACCEPTANCE.md` (engineering targets; not statistical claims)
- **Generation:** interleaved; deep tier; shared chess API `:8064`
- **Blind UI:** existing `eval/framework/blind_ui` (packet-local copy)

---

## C. Dataset composition and provenance

| Artifact | Path |
|---|---|
| Definitions | `cases_source.json` |
| Lock | `cases.jsonl`, `cases_validated.json`, `MANIFEST.json` (`FROZEN`, sha256 `bfea0bda…`) |
| Builder | `build_and_validate_cases.py` |

Categories: move_review, threat_understanding, tactical_mechanism, quiet_positional, strategic_plan, near_equal (4 each). Stockfish MultiPV references attached before generation. Strategic items allow multiple plans; unacceptable assertions listed prospectively.

---

## D. Leakage checks

Forbidden set: 180 position keys from DEV/TEST/FINAL_TEST, S4 YAMLs, Phase 6D.1–6D.3 diagnostics, pilots → `forbidden_fens.json`. Final lock: `leak_ids: []`.

---

## E. Reference evidence validation

python-chess legality + Stockfish ≈150k-node MultiPV references frozen pre-generation. Independent SF used to avoid “intended unsound” construction errors (Phase 6D.3 lesson).

---

## F. Acceptance criteria

See `ACCEPTANCE.md`. Engineering targets (n=24): lower/bounded critical-error rate on D; EG/CIC lift; mild PV lift; no material CC/QR regression; preference tilt to D among non-ties; latency ≤2× and LLM calls ≤2.5× C. No primary composite score.

---

## G. Experimental configuration manifests

Recorded in configs + `generation_summary.json` + per-answer raw (`prompts_sha256`, `tools_sha256`, model, usage).

| Control | Setting |
|---|---|
| Provider | OpenRouter |
| Model alias | `~openai/gpt-luna-latest` |
| Effort | fast=low, deep=high |
| Depth | deep |
| Stockfish | 17.1 |
| Interleave | alternate C→D / D→C by case index |

Alias may resolve to `openai/gpt-6-luna`; interleaved contemporaneous runs are the drift control.

---

## H. Generation completeness and failures

| System | n | Errors | Missing answers |
|---|---|---|---|
| C | 24 | **0** | **0** |
| D | 24 | **0** | **0** |

Source: `generation_summary.json` (`generated_at_utc` 2026-12-05T20:41:42Z). All failures would be retained in raw JSON; none occurred. Answers **not regenerated** after this freeze.

---

## I. Automated evaluation results

Source: `auto_eval.json` (preserved).

| Metric | C | D |
|---|---|---|
| Completeness | 24/24 | 24/24 |
| Mean latency | 24.921 s | 38.666 s (~1.55×) |
| Mean LLM calls | 3.792 | 5.125 (~1.35×) |
| Mean input tokens | 19,674 | 50,958 |
| Sum cost repaired | **$0.093** (aggregate over 24) | **$0.161** (aggregate over 24) |
| Sum cost raw | $0.00 | $0.00 |
| Illegal returned lines | 0 cases | 0 cases |
| Forcedness-language flag | 0 | 0 |
| Soft strategy routing (quiet/strategic/near-equal) | — | 10/12 categories’ soft set |

**What automated checks measure**

- **Illegal lines:** SAN push failures in returned `lines` arrays only — not full prose move extraction.
- **Forcedness language:** regex for phrases like “forced mate” / “only move” / “inescapable” in answer text — not forcedness field verification.
- **Claim tallies:** verifier verdicts on submitted claims — **not** proof that all prose is verified.
- **Skill counts:** occurrences in `tools_called` (repeats counted).

Does not score chess insight or coaching quality.

### Cost / token / latency accounting

| Field | Scope | Notes |
|---|---|---|
| `cost_usd_repaired` | **Per-answer** in raw; **aggregate sum** in summaries | Eval-layer pricing after normalizing `~openai/…` → `gpt-6-luna` |
| `cost_usd_raw` | Per-answer | Often 0.0 due to production alias miss — **not** free inference |
| `usage.llm_calls` / tokens | Per-answer | Consistent with coach `LLMUsage` |
| `latency_s` | Per-answer wall clock | Full `coach.ask` (LLM rounds + chess HTTP + verify) |

Within acceptance overhead caps (latency 1.55× < 2×; LLM calls 1.35× < 2.5×).

---

## J. Computational overhead and orchestration (summary)

Public category aggregates: `orchestration_public_summary.json`.  
**Case-level System D traces:** `orchestration_analysis_sealed.json` — **sealed until ratings lock** (do not use during blind rating).

Skill totals on D: strategy 35, review_move 23, tactics 7, threats 6, explore_line 50.

Category pattern: largest D–C latency/cost gaps in **strategic_plan** and **near_equal** (strategy-heavy); threat category nearly parity.

**Interpretation (pre-unblind):** consecutive `analyze_strategy` bursts and ≥4 strategy calls on one case are flagged for **post-eval** review as candidates for unnecessary repetition — not automatically labeled redundant. Multi-skill use on threat/tactic questions can be legitimate. No production orchestration changes.

---

## K. Remaining methodological limitations

- n=24 directional only  
- Historical intermediate 6A/6B/6C full live compares incomplete  
- Production cost metering still broken for alias (eval-layer repair only)  
- Auto metrics ≠ coaching quality  
- Some synthetic endgame constructions (SF-validated)  
- Model alias resolution uncertainty (mitigated by interleaving)

---

## L. Blind packet / human evaluation (deferred)

A validated blind packet was built (24/24, swap rate 0.5) and a UI session was started, but **human evaluation was not locked**. Packet/UI copies and draft score helpers were removed in the 2026-12-08 cleanup. Rebuild later via `build_blind_packet.py` / `validate_blind_packet.py` from frozen `raw/{C,D}` answers — do not regenerate answers unless a new protocol requires it.

---

## M. Phase 6E (deferred)

Phase 6E feedback-driven improvement remains deferred until Opening / Endgame / integrated coaching capabilities are further along. When resumed: human feedback → validation → failure diagnosis → reusable learning record → controlled improvement → **fresh independent** benchmark (not FINAL_TEST hill-climbing).

---

## Stop point (updated 2026-12-08)

Cumulative human evaluation deferred. Archival record preserved under `STATUS.md`. Evaluation processes stopped. Ready for Phase 7 instructions — no Phase 7 implementation in this cleanup.

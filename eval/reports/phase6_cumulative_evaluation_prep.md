# Phase 6 — Cumulative Agent Evaluation (System C vs System D) and Phase 6E Preparation

**Experiment ID:** `phase6_cumulative_cd_v1`  
**Branch (System D):** `jitarth/phase6d3-strategic-reasoning`  
**System D feature commit:** `79b5621`  
**System C coach commit:** `50bc438` + `eval/baseline/system_c/coach_patch/`  
**Constraint:** No production-agent changes for this evaluation; no FINAL_TEST tuning; no Phase 6E implementation; no unblinding before human lock.

Artifacts: `eval/framework/experiments/phase6_cumulative/`

---

## A. System C and System D definitions

### System C (frozen pre-Phase-6)

Exact reproduction of the official Phase 5 System C pin:

| Field | Value |
|---|---|
| Coach | git `50bc438` worktree `/tmp/coach-system-c-50bc438/services/coach` |
| Patch | `eval/baseline/system_c/coach_patch/` (`review_move` only) |
| Prompts SHA | `c3a79d7…` (matches `config_system_c.json` / `pins_launch.json`) |
| Tools SHA | `87975a47…` |
| Skills | ReviewMove + base analyze/compare/explore/review_game — **no** Knowledge / Threat / Tactics / Strategy |
| Model | OpenRouter `~openai/gpt-luna-latest` (expected resolved `openai/gpt-6-luna`) |

**Not used:** disabling Phase 6 tools on the current prompt as a System C proxy.

Original official A/B/C FINAL_TEST results remain untouched under `eval/framework/experiments/official_v1/`.

### System D (integrated Phase 6D.3)

| Field | Value |
|---|---|
| Coach / engine | Current branch tree (`services/coach`, `services/chess-engine`) |
| Includes | Core+Stockfish, ReviewMove, 6A material verification, 6B investigation policy, 6C Knowledge, 6D.1 Threat Analysis, 6D.2 Tactical Mechanism, 6D.3 Strategic Reasoning |
| Toggles | All Phase 6 feature flags **on** |
| Model | Same OpenRouter Luna alias / efforts as C |

Manifests: `config_system_c.json`, `config_system_d.json`.

---

## B. Frozen experimental protocol

- **Dataset:** 24 fresh cases, 4 per category (move review; threat; tactical mechanism; quiet positional; strategic plan; near-equal).  
- **Role:** `CUMULATIVE_EVAL_HOLD` — `learning_eligible=false`.  
- **Human metrics:** CC, EG, CIC, QR, PV, PLA + critical_error + acceptable + preference + confidence + Ideal Reasoning.  
- **Sole rater:** Jeet.  
- **Acceptance:** `ACCEPTANCE.md` (prospective engineering targets; not statistical claims).  
- **Generation:** interleaved C/D per case; deep tier; shared chess API.  
- **Blind UI:** existing `eval/framework/blind_ui` packet + sealed key.

---

## C. Dataset composition and provenance

| Source | Path |
|---|---|
| Case definitions | `cases_source.json` |
| Validated lock | `cases.jsonl`, `cases_validated.json`, `MANIFEST.json` |
| Builder | `build_and_validate_cases.py` |

Categories (4 each): `move_review`, `threat_understanding`, `tactical_mechanism`, `quiet_positional`, `strategic_plan`, `near_equal`.

Positions are constructed/selected coaching positions with case-specific questions. Stockfish 17.1 MultiPV references attached before answer generation. Strategic items allow multiple defensible plans; unacceptable unsupported assertions listed prospectively.

---

## D. Leakage checks

Forbidden set built from DEV/TEST/`final_test_v1`, S4 YAMLs, Phase 6D.1–6D.3 diagnostics, pilot packets → `forbidden_fens.json` (**180** position keys).

First draft reused several opening/diagnostic FENs → **rejected**. Replacements re-validated; final `MANIFEST.json` status: **`FROZEN`** with `leak_ids: []`.

Related-game leakage avoided by not sampling consecutive positions from the same Lichess game for this battery.

---

## E. Reference evidence validation

For every case:

- python-chess legality of FEN, move lists, candidate/comparison/reviewed moves  
- Independent Stockfish reference (≈150k nodes, MultiPV 3) stored under `reference`  
- Acceptable / unacceptable conclusion lists frozen before generation  

Known caution (from Phase 6D.3): do not mark a move “unsound” solely because a diagnostic intended it so — independent SF must agree. Reviewed-move analyses are recorded for the human rater’s reference packet (not shown in the blind UI).

---

## F. Acceptance criteria

See `eval/framework/experiments/phase6_cumulative/ACCEPTANCE.md`.

Highlights (engineering targets, n=24):

- Lower or bounded critical-error rate on D  
- EG / CIC mean lift; PV mild lift  
- No material CC / QR regression  
- Preference tilt toward D among non-ties  
- Latency / LLM-call overhead caps (≤2× / ≤2.5× C)

No primary composite score.

---

## G. Experimental configuration manifests

Recorded in `config_system_c.json`, `config_system_d.json`, `generation_summary.json` (post-run), and per-answer raw files (`prompts_sha256`, `tools_sha256`, model alias, usage).

| Control | Setting |
|---|---|
| Provider | OpenRouter |
| Model alias | `~openai/gpt-luna-latest` |
| Effort | fast=low, deep=high |
| Depth | deep |
| Stockfish | 17.1 via `:8064` |
| Interleave | alternate C→D / D→C by case index |

**Confound note:** alias may resolve to `openai/gpt-6-luna`; contemporaneous interleaved runs are the drift control (same as official FINAL_TEST practice).

---

## H. Generation completeness and failures

Runner: `run_cd_compare.py` → `raw/{C,D}/<id>.json`.

*(Filled after generation completes — see `generation_summary.json`.)*

All failures / missing answers are retained in raw JSON (not silently dropped).

---

## I. Automated evaluation results

Script: `auto_eval.py` → `auto_eval.json`.

Measures (non-substitutes for human chess quality):

- Completeness / errors  
- Latency, LLM calls, tokens  
- Cost (see §J)  
- Skill routing counts on D  
- Illegal SAN lines in returned `lines`  
- Claim verdict tallies  
- Soft forcedness-language flag  

Does **not** claim prose is fully verified because submitted claims passed.

*(Numeric table filled after `auto_eval.json` exists.)*

---

## J. Computational performance and cost metering

**Issue:** production `coach/pricing.py` looks up `PRICES[model]` with the raw alias `~openai/gpt-luna-latest` → miss → **`cost_usd: 0.0`** despite real token usage. **Production agent was not modified** (evaluation constraint).

**Eval-layer repair:** `ask_one.py` writes `cost_usd_repaired` by normalizing alias → `gpt-6-luna` and applying the same published rates. Tokens / `llm_calls` / latency always preserved.

**Interpretation:** never treat `cost_usd_raw == 0.0` as free inference.

---

## K. Remaining methodological limitations

- n=24 is directional, not a powered RCT  
- Full controlled 6A/6B/6C intermediate comparison was **not** performed historically; cumulative C→D is the priority (ablation toggles remain available later)  
- Incomplete cost metering in production path  
- Automated metrics ≠ coaching quality  
- Some minimal endgame constructions are synthetic (still SF-validated)  
- Model alias resolution uncertainty (mitigated by interleaving)

---

## L. Exact instructions to launch blind human evaluation

**Do not open `sealed_key.json` until scores are locked.**

1. Ensure chess API: `curl -s http://127.0.0.1:8064/v1/health`  
2. Build packet (after generation):  
   `services/coach/.venv/bin/python eval/framework/experiments/phase6_cumulative/build_blind_packet.py`  
3. Serve:  
   ```bash
   cd eval/framework/experiments/phase6_cumulative/blind_eval
   python3 -m http.server 8770
   ```  
4. Open:  
   http://127.0.0.1:8770/rater.html?data=blind_packet.json&rater=jeet  

UI: large board, Staunty pieces, live Stockfish, six-metric rubric, critical_error / acceptable / preference / Ideal Reasoning. **No tool traces shown.**

Save locked scores as e.g. `blind_scores_jeet.json` in that folder before unblinding.

---

## M. Recommendations for Phase 6E (after human results)

Intended learning mechanism (document only — **not implemented**):

Human feedback → validation → failure diagnosis → reusable learning record → architectural destination (Knowledge / Policy / Teaching / Player Model) → controlled improvement → **fresh independent** evaluation.

**Not** conventional weight-updating RLHF.

Process guardrails:

1. Keep `phase6_cumulative_cd_v1` feedback **evaluation-only** initially.  
2. Existing DEV learning records remain development-eligible.  
3. Preserve original official A/B/C baseline artifacts forever as historical.  
4. Formal retirement path: only after a locked human evaluation may a holdout be re-labeled `DEVELOPMENT` with an explicit manifest entry — never silently.  
5. Require a **new** independent benchmark before claiming improvement from feedback-driven changes.  
6. Prefer component ablations (existing toggles) over re-running every intermediate Phase 6 commit.

---

## Outstanding historical comparisons

Complete controlled live comparisons for every intermediate (6A / 6B / 6C alone) were not finished. This cumulative C vs D experiment is the immediate priority. Component toggles on System D remain available for later targeted ablations without reconstructing every historical commit.

---

## Changed evaluation artifacts (no production agent edits)

Under `eval/framework/experiments/phase6_cumulative/`: dataset, manifests, runners, auto-eval, blind packet builder, launch README.  
Report: this file.

---

*Stop point: after blind packet is ready for human rating. Do not unblind; do not implement Phase 6E; do not modify the production agent for score chasing.*

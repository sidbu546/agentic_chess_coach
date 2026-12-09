# Model and engine configuration controls (official v1)

## Required contemporaneous controls

| Variable | Control for A / B / C |
|---|---|
| Provider | OpenRouter, same base URL |
| Model alias | `~openai/gpt-luna-latest` |
| Resolved snapshot | Record `model_resolved` from API response headers/body when available; if unavailable, **document limitation** and run A/B/C **interleaved** in the same time window |
| Effort | fast=`low`, deep=`high` (A: single-pass deep unless otherwise noted) |
| Sampling | Record temperature/top_p if exposed; leave provider defaults identical across systems |
| Dataset | `final_test_v1.0` FINAL_TEST only |
| Protocol | `1.0` |
| Chess engine binary | Stockfish **17.1** (same binary path) |
| Chess-engine **git commit** | **Same commit for B and C** (resolve historical B/C mismatch by pinning one commit before launch) |
| Chess API | Same local service URL/port; schema **0.3.0** |
| Search budgets | Stockfish Threads=1 Hash=128 for service; `review_move` N=150000, ε=0.015, δ=0.10 (C only) |
| Coach base commit | `50bc438` for B and C |
| C-only delta | Phase 5 patch (`review_move` tool + license prompts) — hash prompts/tools into manifest |
| Cache | Disable or equalize prompt caches where controllable; record cache hit rates if exposed |
| Execution order | Interleave cases across systems (or randomized block order) so provider drift hits all equally |

## Historical confounds (do not silently re-score old TEST)

- B chess-engine commit `741edc34…` vs C `b3f57309…`
- Model alias only (no resolved snapshot)
- Sampling settings not frozen in JSON

Those remain limitations of **historical** Phase 5 results. Official v1 runs must not inherit them.

## System A specifics

- Same Luna alias / effort / position / question / player level
- **No** chess tools, Stockfish, rules service, or verifier
- Manifest marks `feature_flags.tools=false`

## Do not

- Change prompts or tool schemas to chase FINAL_TEST scores
- Use different Stockfish versions across B and C
- Unblind human packets during rating

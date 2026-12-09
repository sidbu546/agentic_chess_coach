# Phase 9C — AI Game Explanations

Schema: `knightlife.game_explanations.v1`  
Baseline: Phase 9B.1 `f2c51e5` / evidence `9c7907f` on `jitarth/phase9-workspace-navigation`.

## Architecture

Game Explanations compose existing coach skills with shared Phase 9A/9B Game Review evidence.

1. **Ingest** structured `review_report` (client + optional game identity).
2. **Select** instructional moments (`selection.py`) — bounded, diversified, perspective-aware.
3. **Investigate** with one primary deep LLM pass + shared `ChessTools` budgets (not one LLM call per ply).
4. **Synthesize** narrative, connections, lessons; verify a subset of structured claims.
5. **Follow up** via `/v1/coach/ask` with `explanation_id` injecting artifact context.

Deterministic Game Review classifications are never mutated by the LLM.

## Selection policy

Documented in `coach/game_explanations/selection.py`:

- Seed from review critical moments + exceptional/severe labels.
- Score by instructional diversity and ES loss — not only largest drops.
- Group neighboring plies into episodes (≤2 ply gap).
- Default bound ~6 moments (2–10 configurable).
- Do not force absent themes.
- Labels alone do not guarantee selection.

## Budgets (shared across moments)

Defaults: max_moments=6, max_llm_calls=4, max_tool_calls=36, max_engine_searches=18, max_skill_invocations=24, max_tool_rounds_per_llm=8, max_verification_revisions=1.

## API

- `POST /v1/game-explanations`
- `GET /v1/game-explanations/{id}`
- `POST /v1/game-explanations/{id}/cancel`

Persistence: in-memory session store (lost on coach restart).

## UI

Third workspace mode `explanations` — shared board/tree/engine; right pane `GameExplanationsPanel`.

## Deferred (not in 9C)

SEE/sacrifice screening, Miss cascade refinement, accuracy retune, EC product comparison, latency program, Phase 9D polish.


## Blocking fixes in 9C

- **Moment board navigation:** explanation `ply` indexes the parent before the played move (same as Game Review). UI now navigates to `gameTree.ply === ply + 1`.
- **LLM usage cost:** `LLMUsage` has no `cost_usd` attribute; diagnostics compute cost via pricing helper (or report 0.0 / unknown).
- **Claim verification:** live run recorded `claim_verification_partial:ChessApiError` — structured claims partially verified; NL not fully certified.

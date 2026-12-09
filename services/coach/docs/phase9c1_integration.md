# Phase 9C.1 — Integration corrections

Baseline: Phase 9C `26ba4b9` on `jitarth/phase9-workspace-navigation`.

## Direct OpenAI

- Cause of OpenRouter: `services/coach/.env.local` had been pointed at `https://openrouter.ai/api/v1` with an `sk-or-` key (manual local demo config), overriding `.env.example` Direct OpenAI defaults. No code-level provider fallback.
- Restored: `OPENAI_BASE_URL=https://api.openai.com/v1`, models `gpt-6.2-sol`, Direct `sk-proj-` key.
- Live probe: **Direct URL + key accepted for `/v1/models`**, but **Responses/Chat return HTTP 429 — organization has no credits remaining**.
- **No OpenRouter fallback** was used after restoration.

## ChessApiError root cause

Game Explanations verification posted raw LLM claims (SAN `move`, optional `position_id`) straight to `POST /v1/verify`.

That endpoint requires contract UCI claims on a single `PositionRef` → **HTTP 422** → `ChessApiError`.

**Fix:** route claims through existing `ClaimChecker` (SAN→UCI, `after` lines, `hist_ply_N` via investigation registry). Failed/unsupported verdicts remain honest; status stays `partial` when unsupported.

## Ply semantics

| Layer | Meaning |
|---|---|
| Review / explanation `ply` | Parent before played move (= UCI prefix length) |
| `register_game_position(ply)` | `moves[:ply]` |
| UI board navigation | `gameTree.ply === review_ply + 1` (after played move) |
| Alternative line root | Same parent position as the explained move |

## Budgets

Shared across moments; not reset per historical root. See `ExplanationBudgets`.

## Persistence

In-memory explanation store only (unchanged).

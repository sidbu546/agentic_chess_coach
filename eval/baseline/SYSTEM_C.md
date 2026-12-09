# System C (Phase 5)

System C = frozen System B + `review_move` coach integration.

## Controlled constants (same as official B)

| Field | Value |
| --- | --- |
| Provider | OpenRouter (`OPENAI_BASE_URL=https://openrouter.ai/api/v1`) |
| Model | `~openai/gpt-luna-latest` (fast + deep) |
| Effort | fast=`low`, deep=`high` |
| Max tool rounds | 6 |
| Max revisions | 1 |
| Stockfish | 17.1 |
| Dataset | `2026-11-23.1` |
| Coach worktree | `/tmp/think64-ui` (Person 2 coach) |

## Coach changes for C (minimal)

Documented diffs relative to System B coach at `50bc438`:

1. `coach/chess_client.py` — `ChessClient.review_move` → `POST /v1/review-move`
2. `coach/tools.py` — new LLM tool `review_move` (+ license / forcedness guidance strings in the tool result)
3. `coach/prompts.py` — evidence-license rules + prefer `review_move` for move-review questions

No other coach prompts, verifier, or Luna settings changed.

## Run

```bash
export OPENAI_BASE_URL=https://openrouter.ai/api/v1
export COACH_MODEL_FAST='~openai/gpt-luna-latest'
export COACH_MODEL_DEEP='~openai/gpt-luna-latest'
export COACH_LLM=openai
export COACH_ROOT=/tmp/think64-ui/services/coach
export CHESS_API_URL=http://127.0.0.1:8064
export OPENAI_API_KEY=...   # OpenRouter

# chess service must be schema 0.3.x
services/chess-engine/.venv/bin/python eval/baseline/run_official_c.py --split dev
services/chess-engine/.venv/bin/python eval/baseline/score_official_c.py --split dev
services/chess-engine/.venv/bin/python eval/baseline/compare_b_c.py --split dev
```

DEV decision gate before TEST. Do not tune against held-out TEST.

# Running System B through OpenCode

The teammate coach’s `OpenAIAdapter` constructs `AsyncOpenAI()` with no explicit
`base_url`. The OpenAI Python SDK already picks up:

| Env var | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | API key (OpenCode Console key or OpenAI key) |
| `OPENAI_BASE_URL` | Compatible API root; **omit** to keep `https://api.openai.com/v1` |

No prompt/tool/adapter behavior changes are required for OpenCode.

## Phase 3B commands

```bash
# terminal 1
export STOCKFISH_PATH=/Users/jeet/github/agentic_chess_coach/services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon
cd /Users/jeet/github/agentic_chess_coach/services/chess-engine
.venv/bin/python -m chess_service

# terminal 2
export OPENAI_API_KEY='…'   # OpenCode Console API key — do not commit
export OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1
# Quote the model id — unquoted ~ is expanded by the shell as a home-dir tilde.
export COACH_MODEL_FAST='~openai/gpt-luna-latest'
export COACH_MODEL_DEEP='~openai/gpt-luna-latest'
export COACH_LLM=openai
export COACH_ROOT=/tmp/think64-ui/services/coach
export CHESS_API_URL=http://127.0.0.1:8064

cd /Users/jeet/github/agentic_chess_coach
bash eval/baseline/run_phase3b.sh
```

Smoke one case first (optional):

```bash
/tmp/think64-ui/.venv/bin/python eval/baseline/run_official_b.py \
  --split dev --limit 1 --coach-root "$COACH_ROOT" --chess-url "$CHESS_API_URL"
```

## Compatibility note

The adapter still sends Responses-API options such as `store=False` and
`include=["reasoning.encrypted_content"]`. If OpenCode rejects those, report the
error before changing coach behavior — that would be a separate, explicit change.

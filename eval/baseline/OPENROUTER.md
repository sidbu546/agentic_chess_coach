# Running System B through OpenRouter

The coach `OpenAIAdapter` uses `AsyncOpenAI()`, which already reads:

| Env var | Purpose |
| --- | --- |
| `OPENAI_API_KEY` | put your **OpenRouter** key here (`sk-or-v1-…`) |
| `OPENAI_BASE_URL` | `https://openrouter.ai/api/v1` |

Frozen model: `~openai/gpt-luna-latest` (quote it — shell tilde expansion).

## Commands

```bash
# terminal 1 — chess service (if not already running)
export STOCKFISH_PATH=/Users/jeet/github/agentic_chess_coach/services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon
cd /Users/jeet/github/agentic_chess_coach/services/chess-engine
.venv/bin/python -m chess_service
```

```bash
# terminal 2 — baseline
cd /Users/jeet/github/agentic_chess_coach

export OPENAI_BASE_URL=https://openrouter.ai/api/v1
export COACH_MODEL_FAST='~openai/gpt-luna-latest'
export COACH_MODEL_DEEP='~openai/gpt-luna-latest'
export COACH_LLM=openai
export COACH_ROOT=/tmp/think64-ui/services/coach
export CHESS_API_URL=http://127.0.0.1:8064

printf 'Paste OpenRouter key (sk-or-v1-...), then Enter: '
read -r OPENAI_API_KEY
OPENAI_API_KEY=$(printf '%s' "$OPENAI_API_KEY" | tr -d '\r' | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//')
export OPENAI_API_KEY

python3 -c "import os;k=os.environ['OPENAI_API_KEY'];print(k.startswith('sk-or-'), len(k))"

curl -sS -o /tmp/or_resp.json -w 'HTTP %{http_code}\n' \
  -X POST "$OPENAI_BASE_URL/responses" \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"~openai/gpt-luna-latest","input":"Say hi"}'
echo; head -c 200 /tmp/or_resp.json; echo

# if HTTP 200:
bash eval/baseline/run_phase3b.sh
```

## Note

OpenRouter’s Responses API is stateless and rejects `store: true`. The coach already sends `store=False`. If a request fails on `include=["reasoning.encrypted_content"]` or similar, paste the error before changing coach behavior.

# System B definition (frozen)

## Composition

1. Teammate coach from `services/coach` (branch `siddhanth/person2-webapp-coach-llm-memory-eval` until merged).
2. Phase 2 chess truth service (`services/chess-engine`) with **Stockfish 17.1**.
3. Existing tools only: `analyze_position`, `compare_moves`, `explore_line`, `review_game`, `review_last_move`.
4. Existing `/v1/verify` claim checking and one revision pass.
5. **No** `review_move`, probes, or new evidence schema.

## Required configuration

```bash
# terminal 1 — chess service
cd services/chess-engine
export STOCKFISH_PATH=/path/to/stockfish-17.1
.venv/bin/python -m chess_service   # :8064

# terminal 2 — coach
cd services/coach
export CHESS_API_URL=http://127.0.0.1:8064
export COACH_LLM=openai
export OPENAI_API_KEY=...
export COACH_MODEL_FAST='~openai/gpt-luna-latest'
export COACH_MODEL_DEEP='~openai/gpt-luna-latest'
# OpenCode Console (OpenAI-compatible); omit OPENAI_BASE_URL for api.openai.com
export OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1
# do not use scripted LLM for the official baseline
```

## LLM configuration to record with every run

| Field | Value for official B |
| --- | --- |
| Provider | OpenAI-compatible Responses API (`coach/llm/openai_adapter.py`) |
| Base URL | `OPENAI_BASE_URL` → OpenCode `https://opencode.ai/inference/openai/v1` |
| Model (fast + deep) | `~openai/gpt-luna-latest` (frozen for official B / later C) |
| Effort / reasoning | as in `COACH_EFFORT_FAST` / `COACH_EFFORT_DEEP` defaults |
| Temperature | whatever the adapter sets (record from code at run time) |
| System prompt | `coach/prompts.py` git commit SHA |
| Max tool rounds | as implemented in `CoachAgent.ask` |
| Parallel tool calls | as in openai adapter |

System C must reuse this exact record unless a separate controlled experiment is declared.

## How to run against the frozen dataset

```bash
# After coach is on the tree:
cd services/coach
python -m evaluation.run \
  --llm openai \
  --models '~openai/gpt-luna-latest' \
  --chess-url http://127.0.0.1:8064 \
  --cases ../../eval/dataset/cases.jsonl \
  --split test \
  --yes
```

The Phase 3 harness adapter lives in `eval/baseline/run_system_b.py` and can export
cases into the teammate harness format or call the coach directly when present.

## Status in this environment

Phase **3A** (dataset + calibration) is complete. Phase **3B** (official LLM baseline)
harness is ready under `eval/baseline/run_official_b.py` / `run_phase3b.sh`.

`OPENAI_API_KEY` was **not** available inside the agent environment, so official
System B LLM scores remain **pending**. Run locally:

```bash
export OPENAI_API_KEY=...
export COACH_ROOT=/tmp/think64-ui/services/coach
bash eval/baseline/run_phase3b.sh
```

Coach commit used for the harness: `50bc438` (teammate branch worktree). Do **not**
use scripted LLM as System B. Inspect **DEV** failures only; freeze TEST outputs
without using them for Phase 4 design. See `reports/phase3b_baseline.md`.

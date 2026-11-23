# System B configuration (Phase 3B)

Frozen definition for the official baseline. Fill commit SHAs from the run’s `config_dev.json` after execution.

| Field | Value |
| --- | --- |
| System | Existing teammate coach + Phase 2 Stockfish service + existing tools/verify |
| Coach branch | `origin/siddhanth/person2-webapp-coach-llm-memory-eval` via worktree `/tmp/think64-ui` |
| Coach commit | `50bc43875581caa7e5ebac22ca457bf0203edb80` (worktree HEAD at harness prep) |
| Prompts SHA-256 | `48edb3c1bf36dcb3ed58d104128ae623c7546549575adfa64c25291e58c259c7` (`coach/prompts.py`) |
| Chess-engine commit | `1f5b7e7` (Phase 3A freeze on `jitarth/phase1-rules-service`) |
| Stockfish | 17.1 |
| Dataset | `2026-11-23.1` (118 cases; DEV 83 / TEST 35) |
| Provider | OpenAI-compatible Responses API (`coach/llm/openai_adapter.py`) via **OpenRouter** |
| Base URL | `https://openrouter.ai/api/v1` (`OPENAI_BASE_URL`) |
| API key | `OPENAI_API_KEY` = OpenRouter `sk-or-v1-…` (never commit) |
| Model fast/deep | `~openai/gpt-luna-latest` / `~openai/gpt-luna-latest` (frozen for B and later C) |
| Official run | DEV 83 + TEST 35 complete; see `config_dev.json` / `config_test.json` |
| Effort | fast=`low`, deep=`high` |
| Max tool rounds | 6 |
| Max revisions | 1 |
| `review_move` | **absent** |
| Scripted LLM | **forbidden** for official B |

Engine limits remain the coach’s existing per-level **depth** settings (beginner 12 / intermediate 16 / advanced 20). Provisional probe budget **N=150_000** is measured separately for Phase 4 planning and does not alter System B.

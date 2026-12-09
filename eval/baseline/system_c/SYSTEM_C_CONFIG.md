# System C configuration (Phase 5)

| Field | Value |
| --- | --- |
| System | System B + `review_move` |
| Coach worktree | `/tmp/think64-ui` @ `50bc438` + Phase 5 patch |
| Prompts SHA-256 | `c3a79d7adbaf376a846822951512c2f7f9234ca4bbf00bfb53bc15a0df2ddbf6` |
| Tools SHA-256 | `87975a479f06e0802a9825a124f4a5dea664c072369796df8abf8bb1defb10ce` |
| Provider | OpenRouter |
| Base URL | `https://openrouter.ai/api/v1` |
| Model | `~openai/gpt-luna-latest` |
| Effort | fast=`low`, deep=`high` |
| Max tool rounds | 6 |
| Max revisions | 1 |
| Chess schema | 0.3.0 |
| Stockfish | 17.1 |
| `review_move` policy | N=150000, ε=0.015, δ=0.10 |
| Dataset | 2026-11-23.1 |

Patch snapshot: `coach_patch/`.

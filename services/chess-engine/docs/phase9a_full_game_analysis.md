# Phase 9A — Shared Full-Game Analysis Infrastructure

## Persistence and restart

Game-analysis jobs are stored **in process memory** (`GameAnalysisJobStore`).

- Queued, running, completed, cancelled, and failed jobs are lost on service restart.
- Clients must resubmit after restart.
- Engine search results may still hit the shared `SearchCache` when compatible.
- No external job platform is used.

## Engine workload separation

| Workload | Process / queue |
|---|---|
| Interactive continuous analysis | Dedicated `InteractiveEngine` |
| Coach / ReviewMove / skills | Shared FIFO `EnginePool` |
| Full-game batch jobs | Same `EnginePool`, one ply unit at a time |

Batch jobs sleep(0) between positions so other FIFO callers can interleave.

## Evidence reuse rules

Reuse ply evidence only when game_id, revision_id, config_id, position_key, search scope, and evaluation perspective match. Interactive live analysis must not overwrite batch evidence and vice versa.

## History window (Phase 9B fix)

Batch analysis must reconstruct boards with full move stacks (`build_board`), not bare FENs. Quiet moves after the last capture/pawn move remain part of the Stockfish analysis window and cache key so repetition-sensitive positions do not incorrectly merge.

## Unfinished Phase 9A narrative

The truncated diagnostic phrase “Root cause: importing a ne…” referred to coach/opening **Sicilian contamination when importing a new game**, not an analysis-window bug. Addressed in the conversation-isolation commit on the Phase 9 branch.

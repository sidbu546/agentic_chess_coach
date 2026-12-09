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

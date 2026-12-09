# Phase 9D — Unified Game Review

**Branch:** `jitarth/phase9-workspace-navigation`  
**Baseline:** Phase 9C.1 `6617509` (ancestor)  
**Model / provider:** `gpt-6.2-sol` via Direct OpenAI (`https://api.openai.com/v1`) — unchanged  

## Product

Primary modes: **Analysis** and **Game Review** only. Standalone Game Explanations rail/tab removed; Phase 9C backend reused inside interactive Game Review via the existing CoachPanel.

Internal Game Review stages: `import` → `analyzing` → `report` → `interactive`.

## Implementation highlights

| Area | Change |
|------|--------|
| Navigation | Rail exposes Analysis + Game Review; `enterGameReviewFromRail` resumes or opens import |
| Import | `GameReviewImportModal` — PGN paste/upload, multi-game select, Lichess/Chess.com URL, current game, perspective |
| URL import | Coach `POST /v1/import-game-url` + `game_import.py` (HTTPS allowlist, no off-host redirects, size/timeout limits) |
| Report | Existing deterministic Game Review panel + Start / Resume Review |
| Interactive | Same layout as Analysis: Stockfish + CoachPanel; progressive Phase 9C `mode=summary` overview |
| Coach | Optional `review_session_id` / `review_perspective` / `review_stage` on CoachRequest |
| Architecture | `interactive.py` no longer imports handlers (engine-layer candidate wire) |

## Game URL providers

- **Lichess:** `https://lichess.org/game/export/<id>` (documented public export). Validated live (`bR4b8jno`).
- **Chess.com:** public callback + Published-Data monthly archive match by game id. Private/unlisted games fail with a clear error → paste PGN.
- Unsupported hosts / http / non-allowlisted redirects rejected (SSRF controls).

## Persistence

In-session resume of report, conversation, and explanation artifact. No new database. Durable cross-restart review storage remains deferred to existing teammate storage if/when needed.

## Validation (this run)

| Suite | Result |
|-------|--------|
| chess-engine | **585 passed** (architecture `interactive.py` **fixed**) |
| analysis-schema | **76 passed, 38 skipped** |
| coach | **189 passed** (+ `test_game_import.py`) |
| web | **26 passed** |
| Live Sol summary | **Succeeded** (Direct OpenAI HTTP 200 on sample Scholar’s mate review) |
| Live Lichess import | **Succeeded** |

Screenshots: `docs/phase9d_screenshots/`.

## Deferred (unchanged)

Classifier SEE/quiescence, Brilliant acceptance verification, latency/context optimization, formal evals, OpenRouter, new coach agent.

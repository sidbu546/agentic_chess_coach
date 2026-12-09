# Phase 9 Analysis Workspace + Live Stockfish — Validation

## Architecture
- Dedicated interactive Stockfish process (`InteractiveEngine`), isolated from FIFO coach pool
- Transport: `POST /v1/analyze-live` Server-Sent Events
- Frontend: `useLiveAnalysisSession` + `liveAnalysis` store with generation/position stale rejection
- Layout: left board+notation+utils; right engine above coach; persisted resizers (`think64-layout`)

## Live engine evidence
See `live_engine_events.json` — depths 1→12 on 1.e4 e5 with rising nodes/nps from real UCI.

UI observed after 1.e4: depth 23/35, 2.6M nodes, 1221k nps while remaining on the position.

Isolation: concurrent `/v1/analyze-live` + bounded `/v1/analyze` both succeeded.

## Checklist
A wooden board #f0d9b5/#b58863 — pass
B original pieces + arrows — pass
C adjustable panels — pass (localStorage)
D notation under board — pass
E utils under notation — pass
F Stockfish + Coach simultaneous — pass
G–I live eval/depth/PV updates — pass
J stale rejection via abort+generation — implemented; smoke OK
K process reuse — interactive process persists across position changes
L smooth eval bar — pass (pending opacity, CSS transition)
M engine enable/disable — wired
N interactive does not block bounded analyze — pass
O–Q notation/coach paths preserved — pass (Sol ask reached OpenAI; account out of credits)
R regression: chess-engine api tests 137 passed; coach workspace+coach 58 passed; web tsc exit 0

## Remaining limitations
- OpenAI Sol live coach answer blocked by account billing/credits at validation time
- No screen recording captured in this pass (screenshots + event log instead)
- Interactive max depth default 40 (99 = unbounded); UI select includes infinite
- Info facts moved under collapsible in engine panel (no separate Info tab)

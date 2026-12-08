# Chess truth service — Person 1

Implements the seven endpoints in `../../packages/analysis-schema/openapi.yaml`.
It must work fully without any LLM.

## Status (Phase 2)

Deterministic rules **and** Stockfish 17.1 engine endpoints are real.

| Endpoint | Behaviour |
| --- | --- |
| `GET /v1/health` | `ok` + engine identity when Stockfish is up; else `degraded` |
| `POST /v1/position` | Real (python-chess) |
| `POST /v1/move` | Real |
| `POST /v1/game` | Real |
| `POST /v1/verify` | Rules + engine-backed claims; engine claims → `unverifiable` if down |
| `POST /v1/analyze` | Stockfish MultiPV |
| `POST /v1/compare` | Discovery + root-restricted comparison |

## Layout

```
chess_service/
  api/         FastAPI: routing, OpenAPI validation, CORS, error mapping
  handlers/    one function per endpoint + v0.2 wire serialization
  rules/       deterministic chess primitives (no FastAPI, no engine)
  engine/      Stockfish worker, size-one pool, cache, windows, budgets
```

Dependencies point only downwards: `api → handlers → {rules, engine}`.
`rules` never imports `engine`.

## Stockfish 17.1

Fixtures and CI are pinned to **Stockfish 17.1**. Do not substitute another version.

```bash
# macOS Apple Silicon
mkdir -p services/chess-engine/third_party
cd services/chess-engine/third_party
curl -L -o sf.tar \
  https://github.com/official-stockfish/Stockfish/releases/download/sf_17.1/stockfish-macos-m1-apple-silicon.tar
tar xf sf.tar
export STOCKFISH_PATH="$PWD/stockfish/stockfish-macos-m1-apple-silicon"
```

Ubuntu CI uses `stockfish-ubuntu-x86-64-avx2` from the same release. Binaries under
`third_party/` are gitignored.

## Getting started

Full stack (engine + coach + UI): see the root [README.md](../../README.md).

Engine only:

```bash
cd services/chess-engine
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
export STOCKFISH_PATH=...   # see above
export CHESS_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
.venv/bin/python -m chess_service          # http://127.0.0.1:8064
```

Environment: `STOCKFISH_PATH`, `CHESS_HOST`, `CHESS_PORT` (default 8064),
`CHESS_CORS_ORIGINS`, `CHESS_ENGINE_HASH_MB` (default 64),
`CHESS_ENGINE_HARD_TIMEOUT_S`, `CHESS_REQUIRE_STOCKFISH_17_1` (default on).

## Tests

```bash
cd services/chess-engine
.venv/bin/pytest -q
```

Against a running server:

```bash
cd ../../packages/analysis-schema
CONTRACT_BASE_URL=http://127.0.0.1:8064 pytest tests/
```

## Engine internals (not on the wire)

- One Stockfish process, Threads=1, fixed Hash, `ucinewgame` between searches
- FIFO queue (pool size 1); no overlapping UCI searches
- Soft stop via combined limits; hard watchdog kills + restarts + one retry → 503
- LRU cache of complete results; key includes engine id, options, history window,
  limit, MultiPV, sorted root moves
- History window: FEN after last capture/pawn move + moves since
- Named node budgets (`standard` / `deep`) exist for Phase 3; public API still
  honours contract depth/movetime/nodes

## Known compatibility debt (v0.2)

See Phase 1 notes in git history / `tests/handlers/test_compat_v02.py` for relative
pins and related wire semantics. Engine-side debt preserved for the baseline:

- `better_than` is strict `>` with no margin
- `loss_cp` treats mate as 10000 cp
- `/v1/compare` uses root-restricted search (correcter than the reference's
  separate child searches); contract tests check schema/legality/verdicts, not
  exact centipawn figures

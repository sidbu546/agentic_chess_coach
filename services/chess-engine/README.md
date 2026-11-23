# Chess truth service — Person 1

Implements the seven endpoints in `../../packages/analysis-schema/openapi.yaml`.
It must work fully without any LLM.

## Status (Phase 1)

The **deterministic rules layer** is real. Stockfish is not implemented yet.

| Endpoint | Phase 1 behaviour |
| --- | --- |
| `GET /v1/health` | `status: degraded`, `engine: null` |
| `POST /v1/position` | Real (python-chess) |
| `POST /v1/move` | Real |
| `POST /v1/game` | Real |
| `POST /v1/verify` | Rules claims decided; engine claims → `unverifiable` |
| `POST /v1/analyze` | Validates, then `503 engine_unavailable` |
| `POST /v1/compare` | Validates (incl. legality), then `503 engine_unavailable` |

## Layout

```
chess_service/
  api/         FastAPI: routing, OpenAPI validation, CORS, error mapping
  handlers/    one function per endpoint + v0.2 wire serialization
  rules/       deterministic chess primitives (no FastAPI, no engine)
```

Dependencies point only downwards: `api → handlers → rules`.

## Getting started

```bash
cd services/chess-engine
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m chess_service          # http://127.0.0.1:8064
```

Environment (optional): `CHESS_HOST`, `CHESS_PORT` (default 8064),
`CHESS_CORS_ORIGINS` (comma-separated; empty = localhost any port),
`CHESS_CONTRACT_PATH`.

## Tests

```bash
cd services/chess-engine
.venv/bin/pytest -q
```

Against a running server (rules fixtures must match exactly; engine fixtures are
expected to fail until Phase 2):

```bash
# terminal 1
.venv/bin/python -m chess_service

# terminal 2
cd ../../packages/analysis-schema
CONTRACT_BASE_URL=http://127.0.0.1:8064 pytest tests/ -q
```

## Known compatibility debt (v0.2)

The wire contract is frozen for Phase 1. Where its semantics are imperfect, the
service reproduces them in `handlers/contract_v02.py` and keeps the rules layer
clean. Tests that pin this debt live in `tests/handlers/test_compat_v02.py`.

1. **Relative pins.** A `pin` fact with `absolute: false` is reported whenever an
   enemy slider looks through a piece at a nominally more valuable same-side piece.
   Nothing checks that moving the front piece loses material, that the slider is
   safe, or that the front piece cannot capture the slider. Absolute pins are exact.
2. **Pin description on the wire.** The OpenAPI text says relative pins mean
   "moving is legal but loses material on the ray." That consequence is not
   computed; only the alignment and value ordering are.
3. **One pin per piece in the per-piece view.** When two pin facts name the same
   square, the piece view keeps the last one in fact order (reference behaviour).
4. **Hanging pieces.** Undefended and attacked under the pin-aware attacker filter;
   not a claim that capturing wins material.
5. **Castling UCI echo.** The reference echoes non-standard castling UCI such as
   `e1h1` in `move.uci` while writing `e1g1` into history. This service echoes the
   canonical king destination in both places so
   `next.moves == history + [move.uci]` holds (what the live contract tests require).

## Done when (full service, Phase 2+)

```bash
cd ../../packages/analysis-schema
CONTRACT_BASE_URL=http://localhost:8064 pytest tests/
```

passes against this service with Stockfish installed. Phase 1 passes the
deterministic subset; see the Phase 1 report for the five fixtures that need an engine.

# Agentic chess coach (Think64 / KnightLife)

An AI chess coach that explains positions the way a human coach would. A deterministic
chess service (rules + Stockfish) establishes what is true on the board; an LLM agent
turns that verified evidence into explanations fitted to the player. The web app is the
KnightLife board, coach chat, analysis panel, setup editor, and PGN viewer.

## How the repo is split

```
agentic_chess_coach/
├── packages/analysis-schema/   shared contract (OpenAPI + mock + tests)
├── services/chess-engine/      chess truth service (rules, Stockfish, facts, verify)
├── services/coach/             coach agent, LLM adapter, player memory, evaluation
├── apps/web/                   board, chat, analysis, PGN viewer
└── docs/                       architecture and decisions
```

| Area | Role |
| --- | --- |
| `packages/analysis-schema` | Shared API contract; change only via reviewed PR |
| `services/chess-engine` | Legal moves, analysis, compare, verify, openings/endgame evidence |
| `services/coach` | `POST /v1/coach/ask`, tools, claims, player memory |
| `apps/web` | UI talking to chess `:8064` and coach `:8065` |

## Prerequisites

- **Git**, **Node.js 20+** (npm), **Python 3.12**
- An **OpenAI API key** for live coaching with `gpt-6.2-sol` (optional: without a key the coach runs in scripted mode)
- **Stockfish 17.1** binary for your OS (not committed; see below)

## Full stack setup (recommended)

Three terminals. Default ports:

| Service | URL |
| --- | --- |
| Chess API | http://127.0.0.1:8064 |
| Coach | http://127.0.0.1:8065 |
| Web UI | http://127.0.0.1:5173 |

### 1. Clone

```bash
git clone https://github.com/sidbu546/agentic_chess_coach.git
cd agentic_chess_coach
git checkout main
git pull origin main
```

### 2. Stockfish 17.1

Binaries under `services/chess-engine/third_party/` are gitignored. Download the official **17.1** build for your machine:

**macOS Apple Silicon**

```bash
mkdir -p services/chess-engine/third_party
cd services/chess-engine/third_party
curl -L -o sf.tar \
  https://github.com/official-stockfish/Stockfish/releases/download/sf_17.1/stockfish-macos-m1-apple-silicon.tar
tar xf sf.tar
export STOCKFISH_PATH="$PWD/stockfish/stockfish-macos-m1-apple-silicon"
cd ../../..
```

**Linux (x86-64 AVX2)** — same release tag, different archive:

```bash
mkdir -p services/chess-engine/third_party
cd services/chess-engine/third_party
curl -L -o sf.tar \
  https://github.com/official-stockfish/Stockfish/releases/download/sf_17.1/stockfish-ubuntu-x86-64-avx2.tar
tar xf sf.tar
export STOCKFISH_PATH="$PWD/stockfish/stockfish-ubuntu-x86-64-avx2"
cd ../../..
```

Keep `STOCKFISH_PATH` exported in the shell that starts the chess service (or put it in that shell’s profile).

### 3. Chess engine (`:8064`)

```bash
cd services/chess-engine
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
export STOCKFISH_PATH=...   # from step 2
export CHESS_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
.venv/bin/python -m chess_service
```

Health check:

```bash
curl -s http://127.0.0.1:8064/v1/health
# expect status ok and Stockfish 17.1
```

More detail: [services/chess-engine/README.md](services/chess-engine/README.md).

### 4. Coach (`:8065`)

```bash
cd services/coach
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env.local
```

Edit `.env.local`:

- Set `OPENAI_API_KEY` to a real key for live Sol coaching.
- Keep `CHESS_API_URL=http://127.0.0.1:8064` (or `http://localhost:8064`).
- Defaults use `COACH_MODEL_FAST` / `COACH_MODEL_DEEP=gpt-6.2-sol` and `OPENAI_BASE_URL` if you add one for direct OpenAI (`https://api.openai.com/v1`). For direct OpenAI, set:

```bash
OPENAI_BASE_URL=https://api.openai.com/v1
COACH_LLM=auto
COACH_MODEL_FAST=gpt-6.2-sol
COACH_MODEL_DEEP=gpt-6.2-sol
```

Start:

```bash
cd services/coach
set -a && source .env.local && set +a
.venv/bin/uvicorn coach.app:app --host 127.0.0.1 --port 8065
```

Health check:

```bash
curl -s http://127.0.0.1:8065/v1/health
# expect llm openai (with key) or scripted, models gpt-6.2-sol, chess_api reachable
```

More detail: [services/coach/README.md](services/coach/README.md).

### 5. Web UI (`:5173`)

```bash
cd apps/web
cp .env.example .env
# defaults:
#   VITE_CHESS_API_URL=http://localhost:8064
#   VITE_COACH_API_URL=http://localhost:8065
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173**.

More detail: [apps/web/README.md](apps/web/README.md).

## Quick smoke checks

With all three services up:

```bash
curl -s http://127.0.0.1:8064/v1/health
curl -s http://127.0.0.1:8065/v1/health
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:5173/
```

In the UI: play a few moves, open coach chat, ask something simple (e.g. “What is the material balance?”).

## Optional: mock chess API only

Useful for contract work or UI layout without Stockfish:

```bash
cd packages/analysis-schema
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python mock/server.py    # :8064
```

Engine-backed analysis/claims will be mocked or unverifiable. For the full product experience, prefer `services/chess-engine`.

## Tests

```bash
# Contract
cd packages/analysis-schema && pytest tests/

# Chess engine (needs STOCKFISH_PATH)
cd services/chess-engine && .venv/bin/pytest -q

# Coach (starts schema mock in-process for most tests)
cd services/coach && .venv/bin/pytest -q

# Web
cd apps/web && npm test && npm run typecheck
```

Point contract tests at a live engine:

```bash
cd packages/analysis-schema
CONTRACT_BASE_URL=http://127.0.0.1:8064 pytest tests/
```

## Environment reference

| Variable | Where | Purpose |
| --- | --- | --- |
| `STOCKFISH_PATH` | chess-engine | Path to Stockfish 17.1 binary |
| `CHESS_HOST` / `CHESS_PORT` | chess-engine | Bind address (default `127.0.0.1:8064`) |
| `CHESS_CORS_ORIGINS` | chess-engine | Allow the web origin |
| `CHESS_API_URL` | coach | Chess service base URL |
| `OPENAI_API_KEY` | coach | Live LLM |
| `OPENAI_BASE_URL` | coach | e.g. `https://api.openai.com/v1` |
| `COACH_LLM` | coach | `auto` / `openai` / `scripted` |
| `COACH_MODEL_FAST` / `COACH_MODEL_DEEP` | coach | Default `gpt-6.2-sol` |
| `COACH_CORS_ORIGINS` | coach | Allow the web origin |
| `VITE_CHESS_API_URL` | web | Chess API for the browser |
| `VITE_COACH_API_URL` | web | Coach API for the browser |

Do not commit `.env` / `.env.local` (secrets). `.env.example` files are safe templates.

## Optional advanced pieces

- **Syzygy tablebases** (endgame exact outcomes): see [services/chess-engine/docs/tablebases.md](services/chess-engine/docs/tablebases.md). Not required for basic coaching.
- **Opening catalog rebuild**: see [services/chess-engine/data/openings/README.md](services/chess-engine/data/openings/README.md).
- **Coach evaluation / puzzles**: see [services/coach/evaluation/README.md](services/coach/evaluation/README.md).

## Architecture & working rules

- Design: [docs/architecture.md](docs/architecture.md)
- Contract decisions: [packages/analysis-schema/README.md](packages/analysis-schema/README.md)
- Work on branches; merge through pull requests.
- Changes to `packages/analysis-schema` should be their own PR when possible.
- CI runs contract tests on push; keep it green.

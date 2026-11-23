# Evaluation (Phase 3)

Frozen evaluation infrastructure for **System B** (current coach + Stockfish 17.1) vs later **System C** (`review_move`). No Phase 4 skills live here.

## Layout

| Path | Purpose |
| --- | --- |
| `dataset/` | Frozen cases, splits, manifest, construction notes |
| `calibration/` | Node budget, ε, severity, stability results |
| `baseline/` | System B definition + run harness |
| `PROTOCOL.md` | Metrics, human-eval protocol, success criterion |
| `reports/phase3_baseline.md` | Durable Phase 3 baseline report |

## Quick start

```bash
# Chess service (Stockfish 17.1)
cd services/chess-engine
export STOCKFISH_PATH=/path/to/stockfish-17.1
.venv/bin/python -m chess_service

# Engine ceiling + harness status (no LLM)
services/chess-engine/.venv/bin/python eval/baseline/run_system_b.py \
  --chess-url http://127.0.0.1:8064 --split all --engine-ceiling

# Official System B requires OPENAI_API_KEY + coach tree (see baseline/SYSTEM_B.md)
```

## Frozen parameters

- Dataset version: **2026-11-23.1** (118 cases)
- Split seed: **64** / **65** → 83 dev / 35 test
- **N** = **150_000** nodes (experimental; does not change OpenAPI defaults)
- **ε** = **0.015** expected-score (Lichess logistic / web `winChance`)

Do not silently edit cases; bump version and document replacements.

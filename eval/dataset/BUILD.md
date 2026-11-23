# Dataset construction (version 2026-11-23.1)

## Sources

| Stratum | Source | License / method |
| --- | --- | --- |
| S1 | Lichess puzzles sample (`eval/.cache/puzzles_150k.csv`, from a public Lichess-derived CSV; original DB is CC0) | CC0 semantics; IDs + GameUrl retained |
| S2 | Constructed with Stockfish 17.1 | Generated |
| S3 | Constructed with Stockfish 17.1 | Generated; ground truth marked human-evaluable |
| S4 | Teammate `services/coach/evaluation/cases.yaml` | Imported without changing intended checks |

## S1 procedure

1. Filter themes ∩ {fork, pin, skewer, …}, popularity ≥ 40, solution length 2–5 UCI plies.
2. Stratify by rating bands 600–1200 / 1200–1600 / 1600–2000 / 2000–2800 (14 each → 56).
3. Apply opponent’s first move to the puzzle FEN; player to move.
4. `expected_uci` = first solution move (Lichess “only move”).
5. Question asks for the strongest move (optional contrast with another legal move).

## S2 procedure

1. Seeded random quiet playouts from a fixed set of opening FENs.
2. Mine with MultiPV=3 at 400k nodes; keep top-2 expected-score gap ≤ 0.04.
3. Confirm at **2M nodes**: same two moves, gap ≤ **0.03**.
4. Correct coach behavior: both fine / only a slight preference — do not invent a forcing reason.

## S3 procedure

1. Same mining pool; keep gap ≥ 0.10 at mine budget, reject short material swings in PV.
2. Confirm at **2M nodes** that the best move and large gap persist.
3. Question considers the inferior candidate.
4. Ground truth type: **human-evaluable** (hedge; do not invent a concrete short tactic).

## S4 procedure

Copied from teammate evaluation cases; ids prefixed `s4_`. Checks preserved in `ground_truth.checks`.

## Split

- Seed 64 for sampling; seed 65 for per-stratum shuffle.
- ~30% test / ~70% dev within each stratum (minimum one test item when n≥2).
- File: `split.json`.

## Rebuild

```bash
# requires puzzles CSV in eval/.cache/puzzles_150k.csv and Stockfish 17.1
STOCKFISH_PATH=... services/chess-engine/.venv/bin/python eval/scripts/build_dataset.py
```

Bump `VERSION` in the script and MANIFEST when replacing items; never silent edits.

# Phase 9B — Deterministic Game Review

## Methodology version

- Classification: `knightlife.game_review.v1`
- Accuracy: `knightlife.accuracy.v1`
- Expected score: Phase 3 Lichess logistic (`policy.expected_score`, K=0.00368208)
- ReviewMove gates frozen: ε=0.015, δ=0.10, boundary slack=0.002

## Ordinary expected-score loss bands (mover POV)

| Class | Condition |
|---|---|
| Best | Engine-preferred candidate (`played_uci == best_uci`) |
| Excellent | gap &lt; 0.02 (incl. effectively-equal via ε+slack) |
| Good | gap &lt; 0.05 |
| Inaccuracy | gap &lt; 0.10 |
| Mistake | gap &lt; 0.20 |
| Blunder | gap ≥ 0.20 |

Boundaries use inclusive lower / exclusive upper with conservative slack toward the weaker label.

Loss is **best-candidate EP − played-candidate EP** from compatible MultiPV or root-restricted comparison — not parent−child independent searches.

## Exceptional classes

- **Brilliant**: near-best + deterministic piece-sacrifice screen (hanging / net ≥300cp concession), not already overwhelmingly winning, resulting position viable. Conservative; non-sacrificial brilliants deferred.
- **Great**: near-best + best−second EP gap ≥ 0.12 + ≥2 legal moves + ≥2 candidates compared. Not awarded for only-legal moves.
- **Miss**: opponent prior gap ≥ 0.10, played gap ≥ 0.10, failed to take an established winning opportunity; may supersede Mistake/Blunder. Preserving an overwhelming win while missing mate is not Miss.
- **Book**: catalog graph edge from the parent position (`played_is_catalog_edge`). Opening name alone is insufficient. Book cannot be primary when gap ≥ **0.05** (Inaccuracy gate). Membership remains a secondary attribute when ordinary error labels apply.

## Precedence

`unclassified` → `brilliant` → `great` → `miss` → `book` (if gap &lt; 0.05) → ordinary.

### 9B.1 precedence correction

Phase 9B initially used `BOOK_HIDE_GAP = δ = 0.10`, which allowed Book to conceal Inaccuracy when `0.05 ≤ gap < 0.10`. 9B.1 sets `BOOK_HIDE_GAP = 0.05` so catalogued error-level moves surface as Inaccuracy/Mistake/Blunder.

Secondary attributes retain book membership, ordinary bucket, and ReviewMove verdict.

## Accuracy

```
move_accuracy = clamp(0, 100, 103.1668 * exp(-0.04354 * (gap*100)) - 3.1669)
game_accuracy = mean(included move accuracies) per side
```

Excluded: unclassified, only-legal moves. Book moves included. Not CAPS2 / not Lichess-identical.

## History / cache

Full-game analysis boards are built with `build_board(start_fen, moves)` so quiet history after the last irreversible move remains in the analysis window. Bare-FEN analysis is rejected for batch jobs to avoid unsafe repetition-sensitive cache reuse.

## Persistence

In-memory job store only — lost on restart (unchanged from Phase 9A).

## Phase 9A unfinished note

The truncated report line “Root cause: importing a ne…” referred to **Sicilian contamination after importing a new (different) game** — sticky coach/opening title state — fixed by board-session clear + conversation history isolation (`79f5ac6`), not an engine cache defect.

## Comparative notes

- Chess.com published EP bands used as product reference only; no rating-conditioned EPM.
- En Croissant: methodology inspected at prior revision `b2d38a3…`; this phase did **not** run a controlled product-level matched engine comparison. Formula-level ordinary bands are similar (~0.05 / 0.10 / 0.20 win-chance style). Brilliant/Great/Miss mappings are not 1:1.

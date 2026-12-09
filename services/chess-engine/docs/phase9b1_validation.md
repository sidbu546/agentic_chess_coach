# Phase 9B.1 — Validation and classification hardening

Baseline: `e7ae6e5`. Hardening commit follows on `jitarth/phase9-workspace-navigation`.

## Exact implementation paths

| Concern | Path | Symbols |
|---|---|---|
| Expected-score transform | `chess_service/skills/policy.py` | `expected_score`, `score_to_mover_cp`, `EPSILON`, `DELTA` |
| Constants / bands | `chess_service/game_analysis/methodology.py` | all `BAND_*`, `BRILLIANT_*`, `GREAT_*`, `MISS_*`, `BOOK_HIDE_GAP`, accuracy A/B/C |
| Ordinary + precedence | `chess_service/game_analysis/classify.py` | `ordinary_from_gap`, `classify_ply`, `_gap_from_assessment` |
| Brilliant final | `classify.py` `assess_brilliant` | uses `screen_sacrifice` |
| Sacrifice **screening** | `chess_service/game_analysis/sacrifice.py` | `screen_sacrifice` (candidate only) |
| Great final | `classify.py` `assess_great` | |
| Miss final | `classify.py` `assess_miss` | |
| Book | `classify.py` `_book_membership` + pipeline `_cheap_opening` | `played_is_catalog_edge` |
| Accuracy | `chess_service/game_analysis/accuracy.py` | `move_accuracy`, `aggregate_accuracy` |
| Critical moments | `chess_service/game_analysis/report.py` | `_critical_from_classes` |
| Selective deepen | `chess_service/game_analysis/pipeline.py` | `_needs_deepen`, `_classification_deepen_candidates` |

### Screening vs final eligibility

- **Stage B screening** (`_classification_deepen_candidates`): near-boundary gaps, sacrifice SAN heuristics, prior-opponent error patterns → may re-search.
- **Final Brilliant**: near-best (`gap ≤ ε+slack` or engine-preferred) **and** `screen_sacrifice.candidate` **and** `eligible_brilliant_material` **and** search not `failed`.
- **Final Great / Miss / Book / ordinary**: assigned only in `classify_ply` after evidence is fixed.

## Complete rules (post-9B.1)

### Expected score
`expected_score(cp) = 1/(1+exp(-0.00368208*cp))` with mate → ±10000 cp before logistic. Gap = best_ES − played_ES (mover POV). Negative gaps clamped to 0 with uncertainty flag.

### Ordinary
- Best: `played_uci == best_uci`
- Excellent: `gap < 0.017` (ε+slack) or `< 0.022`
- Good: `gap < 0.052`
- Inaccuracy: `gap < 0.102`
- Mistake: `gap < 0.202`
- Blunder: else

### Brilliant
- Near-best: engine-preferred or `gap ≤ 0.017`
- Material: **nominal inventory** (not engine eval). Piece gift ≥300cp **or** hanging piece risk ≥300cp **or** exchange sac (R/Q for minor, net ≥200, en prise)
- Viable: played ES ≥ 0.35; not already won: prior best ES < 0.92
- Excludes: equal trades, non-hanging temporary losses below thresholds
- **Does not** search opponent acceptance/refusal lines; soundness = viable played score + near-best

### Great
- Near-best; ≥2 legal moves; ≥2 MultiPV candidates; best−second ES ≥ 0.12; completeness not failed/incomplete
- Scope explicitly **investigated candidates only**

### Miss
- Prior opponent gap ≥ 0.20
- Played gap ≥ 0.10
- Best ES ≥ 0.70 (or mate); played ES ≤ 0.55
- Opportunity swing (current best ES − pre-opponent-move ES) ≥ 0.15
- Forfeited fraction ≥ 50%; preserving ES≥0.90 while missing mate → not Miss
- May supersede Mistake/Blunder as primary

### Book / precedence
`unclassified → brilliant → great → miss → book (gap < 0.05) → ordinary`

**9B.1 fix:** `BOOK_HIDE_GAP` 0.10 → **0.05** so Book cannot conceal Inaccuracy.

### Accuracy
Unchanged formula; **9B.1:** suppress displayed accuracy unless ≥3 included moves or ≥50% coverage.

## Defects corrected in 9B.1

1. Book hid Inaccuracy for `0.05≤gap<0.10`.
2. Great ignored near-best non-rank-1 candidates; now allows near-best; rejects failed search.
3. Sacrifice hanging check used wrong side after `push` (false negatives).
4. Hanging piece gifts (no capture) were invisible to material delta — now use hanging exposure.
5. Exchange sacrifices (R/Q for minor) eligible when en prise.
6. Accuracy overclaimed with 1-move samples — coverage gate.
7. Miss cascade sensitivity reduced (prior 0.20, swing, best/played ES gates) — mutual-blunder cascades can still accumulate Misses (documented limitation).
8. UI: always show all ten classification rows.

## En Croissant comparison

**Product run blocker:** En Croissant app data exists locally but GUI/source at `b2d38a3` is not runnable for matched batch analysis in this environment.

**Same-evidence comparison** (documented win% bands on identical stored scores): ordinary agree high (0 disagreements in diagnostic set for mapped categories). Exceptional !! / ! / Miss / Book are **not** 1:1. See `docs/phase9b1_diagnostics.json`.

## History cache

`build_board` full stacks + analysis_window: identical FEN with different quiet history → distinct `(fen, moves)` cache identity. Test: `tests/game_analysis/test_history_cache.py`.

# FINAL_TEST v1.0 construction

**Version:** `final_test_v1.0`  
**Seed:** `20261126`  
**Role:** FINAL_TEST only — never for agent development  
**Historical preserved:** `2026-11-23.1` (untouched)

## Allocation

15 × S1, S2, S3, S4 (60 total).

## Leakage controls

- Excluded historical puzzle IDs, game URLs, and resulting FEN keys from `cases.jsonl`.
- New S1 IDs use `stable_id("s1", "ft1", puzzle_id)` so they cannot collide with historical s1 hashes.
- S2/S3 mined with a distinct RNG seed and banned FEN set.
- S4 authored in `../s4_final_test_v1.yaml` with `s4_ft_*` ids (no historical id reuse).
- Post-build: zero hard FEN overlaps vs historical (verified).

## Rebuild

```bash
STOCKFISH_PATH=services/chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon \
  services/chess-engine/.venv/bin/python eval/scripts/build_final_test_v1.py
```

Bump version if replacing items; never silent edits.

## Predefined subsets (chosen before system outputs)

See `index.json` and `human_subset_selection.json`:

- `human_eval_subset_24` — stratified 6×S1–S4 for official blind B/C (seed `20261126+11`)
- `detailed_annotation_subset` — nested **8** inside the 24 (seed `20261126+13`)
- `detailed_annotation_subset_legacy_12` — earlier 12-case list (superseded for official workload)
- `system_a_human_subset` — **deferred** for official v1 human workload

Full-60 blind B/C extension remains possible later with separate denominators.

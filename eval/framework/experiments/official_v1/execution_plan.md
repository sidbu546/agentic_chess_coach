# Official run plan — protocol v1.0 (FROZEN launch)

## Stop conditions (met)

1. Sole rater finished DEV calibration (6 pilot cases) under `human_rubric_v1.0`.
2. Rubric / acceptance ambiguities resolved; `acceptance_criteria.md` **frozen** (2026-11-27).
3. Chess-engine commit pinned identically for B and C; prompt/tool hashes in `pins_launch.json`.
4. Human subsets selected **before** FINAL_TEST answers: `human_eval_subset_24` + nested detail-8 (`human_subset_selection.json`).

## Automatic evaluation (60 × A/B/C)

1. Chess service @ schema 0.3.0, Stockfish 17.1, pinned commit.
2. Coach B = clean `50bc438` (no `review_move`); Coach C = Phase 5 patch.
3. Per-case interleaved order: **A → B → C** (`run_final_test_abc.py`).
4. Persist raw traces under `raw/{a,b,c}/` + `run_manifest.json`.
5. Score automatic metrics; keyword S2/S3 = exploratory.

## Blind human (primary): B vs C on **24** — sole rater

1. Build blinded packet for `human_eval_subset_24` only (`blind_ui/prepare_packet.py`).
2. Seal key offline; do not unblind until export locked.
3. Six metrics + CE/acceptable + preference + qualitative + Ideal Reasoning.
4. Detailed claim/concept annotation on nested **8** after answers exist.
5. Optional System A human: **deferred**.
6. Full-60 extension remains possible later with separate denominators.

## Feedback isolation

FINAL_TEST feedback: `learning_eligible=false`. No Phase 6 / agent deploy from this packet.

# Official v1 workload (adjusted)

## Automatic generation

| System | Cases | Notes |
|---|---|---|
| A | 60 | vanilla Luna, no tools |
| B | 60 | clean coach @ 50bc438 |
| C | 60 | Phase 5 patch (`review_move`) |

Interleaved per case: A → B → C.

## Human annotation (initial)

| Task | n | Est. time |
|---|---|---|
| Blind B/C rubric (`human_eval_subset_24`) | 24 pairs | **~3–5 h** |
| Nested detailed claim/concept | 8 | **~1.5–2.5 h** |
| Ideal Reasoning (on 24, as collected) | ≤24 | included above / +0.5–1 h |
| Optional System A human | deferred | — |
| Full-60 blind extension | later | ~+4–7 h |

Do not extrapolate the 24-case human rates to the full 60 without qualification.

## Selection artifact

`eval/dataset/final_test_v1/human_subset_selection.json` (seeds `20261126+11` / `+13`).

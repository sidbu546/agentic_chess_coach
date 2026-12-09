# Official experiment package — protocol v1.0

**Status:** acceptance frozen; FINAL_TEST launch authorized under single-rater protocol.

## Hypothesis

Structured `review_move` evidence and explanation licenses improve explanation reliability without materially reducing tactical correctness, answer usefulness, or computational efficiency.

| Layer | Scope |
|---|---|
| Automatic A/B/C | all **60** FINAL_TEST |
| Blind human B/C | prospectively selected **24** (6×S1–S4) |
| Detailed claims | nested **8** |
| System A human | deferred |

Do **not** extrapolate n=24 human metrics to n=60 without qualification.

## Key files

| File | Purpose |
|---|---|
| `acceptance_criteria.md` | **Frozen** engineering targets + denominators |
| `pins_launch.json` | Engine/coach commits + prompt/tool hashes |
| `config_system_{a,b,c}.json` | Per-system manifests |
| `run_final_test_abc.py` | Interleaved A→B→C runner |
| `confounds_and_controls.md` | Controls |
| `../../dataset/final_test_v1/human_subset_selection.json` | Reproducible 24+8 selection |

## Dataset

- FINAL_TEST: `eval/dataset/final_test_v1/` (`final_test_v1.0`, seed `20261126`)

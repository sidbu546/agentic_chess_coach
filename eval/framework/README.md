# KnightLife evaluation framework (protocol v1.0)

Permanent experimental subsystem. Separate from production agent behavior.

| Path | Role |
|---|---|
| `PROTOCOL_v1.md` | Evaluation protocol v1.0 |
| `registries/` | Systems, metrics, hypotheses |
| `schemas/` | Versioned JSON schemas |
| `dataset/` | Leakage plan + integrity checks |
| `human/` | Annotation handbook + learning eligibility |
| `stats/` | Aggregation, agreement, resampling |
| `figures/` | Figure JSON (+ optional PNG) generation |
| `experiments/` | Ablation matrix + run manifests |
| `blind_ui/` | Redesigned blind rater + packet builder |
| `pilot/` | DEV-only pilot (frozen answers) |
| `tests/` | Framework unit tests |

Historical Phase 3–5 artifacts remain under `eval/baseline/`, `eval/PROTOCOL.md`, `eval/reports/`.

## Quick start — DEV pilot UI

```bash
# from repo root
python3 -m eval.framework.pilot.run_dev_pilot
# or
python3 eval/framework/pilot/run_dev_pilot.py

cd eval/framework/pilot/results
python3 -m http.server 8766
# open http://127.0.0.1:8766/rater.html?data=pilot_packet.json&rater=yourname
```

**Rater model:** sole human evaluator for the current process (multi-rater optional). DEV calibration is complete — see `eval/reports/eval_single_rater_protocol_update.md`.

Do **not** unblind `sealed_key.json` during rating. Do **not** run official FINAL_TEST until acceptance criteria are approved and configs pinned. No Phase 6 / agent edits until after the official baseline.

## Tests

```bash
python3 -m unittest eval.framework.tests.test_framework_core -v
```

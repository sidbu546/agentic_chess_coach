# Rater launch instructions — protocol v1.0 (single-rater)

## Before official evaluation

1. Complete DEV calibration on the 6 pilot cases — see **`CALIBRATION_DEV_PILOT.md`** (**sole rater**; complete for this project).
2. Resolve any remaining rubric wording; freeze `human_rubric_v1.0` (or bump if definitions change).
3. Obtain approval for acceptance criteria and FINAL_TEST launch (`eval/reports/eval_official_v1_prep.md`).

## Sole-rater session (current process)

```bash
cd eval/framework/pilot/results   # or official packet dir
python3 -m http.server 8766
```

Open:

```text
http://127.0.0.1:8766/rater.html?data=<packet>.json&rater=<stable_id>
```

For official FINAL_TEST, generate a blinded packet with `blind_ui/prepare_packet.py` (fixed `--rater-seed` for reproducibility). Multi-rater packets remain supported in code but are **optional**.

### Rules

- Do not open `sealed_key.json` while rating.
- Do not edit frozen answers.
- Use Export / Mark submitted when finished; keep the downloaded JSON immutable.
- Autosave uses localStorage keyed by experiment + rater id.
- Neutral Stockfish in the UI is a rater aid, not a system score.

### Scoring checklist per case

1. Read question + player level; inspect board (+ engine aid as needed).
2. Read Answer A and Answer B fully.
3. Score CC, EG, CIC, QR, PV, PLA independently (or N/A / Unable).
4. Set critical-error and acceptable flags for each.
5. Set preference + confidence; add reason for strong preferences / major errors.
6. Optional qualitative corrections; Ideal Reasoning on calibration / as required.

## Complementary reliability (always pair with human scores)

| Layer | Role |
|---|---|
| Independent Stockfish reference | Move quality / gaps |
| Deterministic rules / legality | Board truth |
| Claim-level factual checks | Verifiable statements |
| Rubric definitions (handbook) | Stable coaching dimensions |
| Blind paired A/B presentation | Reduce identity bias |
| Agent execution metrics | Cost, tools, routing |

Keep **human coaching-quality** (EG/PV/PLA/QR/CIC + preference) separate from **mechanically verifiable chess correctness** (CC where checkable, claim precision, S1 recall, CE when chess-false).

## After submit

Store raw JSON under a versioned experiment folder. Aggregation and unblinding are offline (experiment lead).  

**Limitation:** Single-rater results are subjective; do not claim independent expert consensus.

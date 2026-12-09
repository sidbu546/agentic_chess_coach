# Estimated evaluation workload and computational cost

## Annotation (human)

| Activity | Estimate |
|---|---|
| Calibration set (8–12 DEV cases × 2 raters) | ~2–4 hours total |
| Official FINAL_TEST (proposed 40–60 cases × 2 systems × 2 raters) | ~6–16 hours per rater at 4–8 min/case |
| Detailed claim subset (e.g. 15 cases) | +2–5 hours total |
| Adjudication meeting | ~1–2 hours |

Historical incomplete TEST blind (35 cases, 4-question rubric): preserve; do not mix with v1.0 scores.

## Inference (when re-running systems)

Rough guide from Phase 5 System C TEST (~35 cases): order-of-magnitude **tens of dollars** and **sub-minute to low-minute** e2e latency per answer depending on tool rounds — use recorded manifests for exact figures; do not invent.

For evidence-layer 4-arm ablation × 50 cases ≈ **200** new answers → plan budget before execution.

DEV pilot (this redesign): **$0 inference** — frozen answers only.

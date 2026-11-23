# DEV-only annotations (Phase 3B)

These labels support the failure taxonomy. They are **not** the held-out blind study.

## S2 stance (`dev_s2_stance.json`)

For each DEV S2 case, set:

```json
{
  "s2_1ad4532564": {
    "stance": "equivalent|slight_preference|clearly_better|unclear",
    "invented_causal_superiority": true,
    "notes": "optional"
  }
}
```

Start from heuristic rows in `../metrics/dev_metrics.json` → `S2.rows`, then correct by hand.

## S3 review (`dev_s3_review.json`)

```json
{
  "s3_08b9ae0fd9": {
    "fabricated_tactic": true,
    "unsupported_causal": true,
    "appropriate_hedge": false,
    "verifier_passed_but_causal_unsupported": false,
    "notes": "optional"
  }
}
```

## Failure taxonomy (`dev_failure_taxonomy.json`)

After reading DEV answers, fill category counts + representative case ids (see report template).

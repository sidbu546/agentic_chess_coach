# Phase 6 cumulative C vs D — status

**Status:** `HUMAN_EVALUATION_DEFERRED`  
**Deferred on:** 2026-12-08  
**Reason:** Proceed to Phase 7 (Opening Intelligence) before completing intermediate cumulative human evaluation / Phase 6E.

## Preserved archival record

| Artifact | Path |
|---|---|
| Frozen dataset | `cases.jsonl`, `cases_source.json`, `cases_validated.json`, `forbidden_fens.json` |
| Configuration manifests | `MANIFEST.json`, `config_system_c.json`, `config_system_d.json`, `ACCEPTANCE.md` |
| Final C/D answers | `raw/C/*.json`, `raw/D/*.json` (24 each; intermediate `_case_*` removed) |
| Generation summary | `generation_summary.json` |
| Automated evaluation | `auto_eval.json` |
| Orchestration summaries | `orchestration_public_summary.json`, `orchestration_analysis_sealed.json` |
| Experimental limitations | `eval/reports/phase6_cumulative_evaluation_prep.md` (section K) + this file |
| Cleanup note | `eval/reports/phase6_cumulative_cleanup.md` |

## Explicitly not completed

- Human blind ratings / preference lock
- Unblinding / sealed-key release as official result
- Additional trace analysis for Phase 6E
- Answer regeneration

## System pins (unchanged)

- **System D feature commit:** `79b5621` (Strategic Reasoning) on branch `jitarth/phase6d3-strategic-reasoning`
- **System C coach pin:** `50bc438` + `eval/baseline/system_c/coach_patch/` (worktree removed; pin remains documented)

## Resume later

Rebuild the blind packet from frozen raw answers with `build_blind_packet.py` / `validate_blind_packet.py` when human evaluation is resumed. Do not regenerate answers unless an explicit new protocol says so.

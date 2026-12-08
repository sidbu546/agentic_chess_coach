# Phase 6 cumulative C/D evaluation — cleanup (2026-12-08)

**Decision:** Defer human cumulative evaluation; proceed to Phase 7 Opening Intelligence.  
**Experiment status:** `HUMAN_EVALUATION_DEFERRED` (`eval/framework/experiments/phase6_cumulative/STATUS.md`).

## Processes terminated

| Process | Port / role |
|---|---|
| `python3 -m http.server` (cumulative blind UI) | **8771** |
| `python3 -m http.server` (official A/B/C blind UI serve) | **8767** |
| `python -m chess_service` (eval session Stockfish API) | **8064** |
| Orphaned Stockfish binary from that session | (no listen port) |

System C generation worktrees under `/tmp` removed and pruned.

## Ports released

Verified free after shutdown: **8064**, **8767**, **8771**.

## Removed

- `blind_eval/` packet, UI copies, vendor mirror, draft/seed score files, launch HTML
- Intermediate `raw/{C,D}/_case_*.json` duplicates
- `generation_run.log`
- `/tmp` coach System C / think64-ui worktrees used for this experiment
- Ephemeral `/tmp/cd_*` rating helpers

## Preserved

- Frozen dataset + configs (`cases*.json*`, `MANIFEST.json`, `config_system_{c,d}.json`, `ACCEPTANCE.md`, `forbidden_fens.json`)
- Final answers `raw/C/*.json`, `raw/D/*.json` (24 each)
- `generation_summary.json`, `auto_eval.json`
- `orchestration_public_summary.json`, `orchestration_analysis_sealed.json`
- Reproducibility scripts (`run_cd_compare.py`, `ask_one.py`, `auto_eval.py`, builders, blind packet builders for resume)
- Prep/limitations report `phase6_cumulative_evaluation_prep.md` (updated)
- Phase 6D.3 implementation at commit **`79b5621`**
- Official A/B/C artifacts, shared `eval/framework/blind_ui`, knowledge, skills, production services (untouched)

## Not done (by design)

- Human rating lock / unblinding
- Extra orchestration / Phase 6E learning-record work
- Phase 7 implementation

## Cleanup limitations

- Large unrelated untracked trees under `eval/` (pilot, official_v1, framework scaffolding) were **left in place** — not part of this cumulative-cleanup commit.
- Browser `localStorage` draft scores (if any) remain only in the user’s browser; not archived as official human eval.
- Official A/B/C blind UI on 8767 was stopped as part of releasing eval HTTP servers; artifacts under `official_v1/` were not deleted.

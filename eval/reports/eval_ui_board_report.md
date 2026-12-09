# Evaluation UI — board, live analysis, validation

**Date:** 2026-11-26  
**Scope:** Blind eval / DEV calibration UI only. No FINAL_TEST run, rubric change, agent change, or Phase 6.

---

## A. Root cause of the missing chessboard rank

1. **Original Unicode board:** Custom CSS grid with `aspect-ratio: 1` + `height: 100%` inside a constrained column clipped the bottom rank; Unicode glyphs also overflowed cells and were hard to read.
2. **Packet FEN bug (separate):** Blind packets built with system `python3` (no `python-chess`) fell back to `start_fen`, so move histories (e.g. Scholar’s mate) showed the empty start position. Fixed: require venv python-chess; client recomputes FEN from `position.moves`.
3. **Sticky-panel clip:** `overflow: auto` on the left sticky column clipped top ranks when scrolling to Stockfish. Removed internal overflow; page scroll is used instead.

---

## B. Board and layout changes

- **~40% / ~60%** split; tighter horizontal padding; board **~480–560px** on typical desktop.
- Sticky left analysis column; A/B answers side by side; dark theme retained.
- **Production Chessground** + **Staunty SVG** pieces (from Think64 `apps/web`), orange board theme (`#ffffff` / `#f28c28`), in-board coordinates, last-move / dest / check highlights.
- Flip, undo/redo, reset; drag + click-to-move; promotion picker; castling/EP via chess.js legality.
- Variations explored on a **copy** of the position; Reset restores the evaluation root.

Artifacts: `eval/framework/blind_ui/{rater.html,app.mjs,vendor/**}`.

---

## C. Stockfish integration approach

Browser calls existing local chess service `POST http://127.0.0.1:8064/v1/analyze` (Stockfish 17.1). Debounced + aborted on rapid navigation. No new engine binary; rater usage **not** counted as agent cost.

---

## D. Reference engine configuration

See `eval/framework/blind_ui/REFERENCE_ANALYSIS.md`.

| Mode | Limits |
|---|---|
| Live exploratory | depth **18**, MultiPV **1–5** (default 3) |
| Fixed-budget reference (case root) | depth **22**, MultiPV 3 |
| POV | White |
| Game-over | Checkmate/stalemate shown explicitly; no fake PVs |

---

## E. Position validation results

```bash
services/chess-engine/.venv/bin/python eval/framework/blind_ui/validate_positions.py
```

- Historical 118: OK  
- FINAL_TEST 60: OK  
- Pilot packet 6: OK  
- **n_problems: 0** (`validation_report.json`)

---

## F. Genuinely invalid / misaligned cases

None found after FEN rebuild. Incorrect **claims inside answers** are left intact (that is what raters judge).

---

## G. Test results

| Check | Result |
|---|---|
| 8×8 + coordinates + Staunty pieces | Pass |
| Board ~480px+ @ 1440 viewport | Pass (~483–498px) |
| Live MultiPV + eval bar | Pass |
| Click PV → board explores; Reset restores | Pass |
| Case switch clears/reanalyzes | Pass |
| Checkmate FEN + mate status | Pass (after FEN + game-over handling) |
| Rubric / autosave / export unchanged | Pass |
| Independent `rater=` localStorage | Pass |

---

## H. Screenshots

- `eval/reports/ui_eval_screenshots/01_desktop_main.png`
- `eval/reports/ui_eval_screenshots/02_stockfish_panel.png`

---

## I. Launch commands

```bash
# 1) Chess service (Stockfish 17.1) on :8064 — keep running

# 2) Rebuild pilot packet + sync UI (python-chess required)
services/chess-engine/.venv/bin/python eval/framework/pilot/run_dev_pilot.py

# 3) Serve UI
cd eval/framework/pilot/results && python3 -m http.server 8766

# 4) Open (separate rater ids)
# http://127.0.0.1:8766/rater.html?data=pilot_packet.json&rater=jeet
# http://127.0.0.1:8766/rater.html?data=pilot_packet.json&rater=teammate
```

Or: `bash eval/framework/blind_ui/serve_pilot.sh`

**Stop:** resume DEV calibration in this UI. Do not start FINAL_TEST / Phase 6.

# Blind eval rater UI

Rate held-out TEST System B vs C answers with the board and **live** Stockfish lines.

## Open

```bash
# terminal 1 — chess service (schema 0.3.x)
export STOCKFISH_PATH=.../stockfish-macos-m1-apple-silicon
cd services/chess-engine && .venv/bin/python -m chess_service

# terminal 2 — static UI
cd eval/baseline/system_c/blind_eval
python3 -m http.server 8765
```

Then open: **http://127.0.0.1:8765/rater.html**

## Layout

- Left: question, level, board, live Stockfish MultiPV (eval pills + PV)
- Right: Answer A / B, rubric scores, RLHF correction fields
- Header: prev/next, jump, **Save & download JSON**

Live analysis hits `http://127.0.0.1:8064/v1/analyze` at depths 12 → 16 → 20 → 24.

## RLHF fields

Use these to correct agent behavior (not only when q2=yes):

- **Correction for Answer A / B** — what that answer got wrong / how it should be rewritten
- **Preferred coaching behavior** — ideal explanation license / teaching for this item

Exported as `rlhf_A`, `rlhf_B`, `rlhf_overall` in the scores JSON.

## Scores

- Autosaves to browser `localStorage`
- Click **Save & download JSON**, then replace `test_blind_scores_jeet.json`

Do **not** open `test_blind_key.json` until scoring is finished.

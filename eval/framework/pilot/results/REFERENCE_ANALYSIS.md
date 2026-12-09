# Reference analysis policy (human eval UI)

Live Stockfish in the blind UI is a **neutral rater aid**. It is not part of agent scoring.

| Setting | Value |
|---|---|
| Engine | Stockfish **17.1** via local chess service `:8064` |
| Live exploratory | Progressive depths **8→30**, then continuous short movetime refreshes; MultiPV **1–5** (default 3). UI updates after each step — does not stop while engine is on. |
| Fixed-budget reference (case root) | depth **22**, MultiPV 3 |
| POV | Scores shown from **White’s** perspective |
| Cost attribution | **Excluded** from agent inference cost/latency |

Does **not** show system ids, agent traces, `review_move` licenses, or expected-answer labels.

Stockfish’s top move is not by itself a complete pedagogical explanation.

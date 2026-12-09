# `review_move` (Phase 4)

Additive skill endpoint: `POST /v1/review-move`.

Server policy (not caller-tunable): Stockfish 17.1, **N = 150 000**, **ε = 0.015**, **δ = 0.10** (Lichess logistic expected-score).

## Algorithm

1. Discovery search (MultiPV=1) → engine best move.
2. If reviewed == best → `BEST` / `NONE` (no further searches).
3. Else same-search root-restricted comparison of `{best, reviewed}`.
4. Expected-score gap → `EFFECTIVELY_EQUAL` / `SLIGHTLY_WORSE` / `MEANINGFULLY_WORSE` (conservative boundary slack).
5. Only if meaningfully worse: inspect PV for V1 anchors (`MATE`, `MATERIAL_LOSS`, `FORCED_DRAW`); confirm deep hits with a re-search; else `GRADUAL`.
6. Light forcedness on the position after the reviewed move (`UNIQUE_OR_NEAR_UNIQUE` / `MULTIPLE_STRONG_REPLIES` / `UNKNOWN`).

## Explanation licenses (for Phase 5 coach)

| Verdict / mode | Coach may |
| --- | --- |
| BEST / EFFECTIVELY_EQUAL (`NONE`) | Not invent a superiority story |
| SLIGHTLY_WORSE (`SLIGHT_ONLY`) | State a *small* engine preference only |
| CONCRETE | Cite verified line, anchor, forcedness-qualified language |
| GRADUAL | State meaningful preference + no single verified tactical cause |

`GRADUAL` is success: the service must not force a mechanism.

Internal modules (`skills/policy.py`, `anchor.py`, `forcedness.py`, `review_move.py`) are not LLM tools.

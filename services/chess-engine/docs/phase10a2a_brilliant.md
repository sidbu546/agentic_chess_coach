# Phase 10A.2a Brilliant classification

Baseline commit `c9836d8`. Game Review methodology `knightlife.game_review.v1.2`. Accuracy remains `knightlife.accuracy.v1`. The tests and game runs in this report use development material and Stockfish 17.1. No model calls or formal evaluation data are involved.

## Production decision

`pipeline.run_pipeline → classify_game → classify_ply → assess_brilliant` uses existing evidence. The report row contains the material screen and a separate Brilliant decision with reasons. The classifier issues zero UCI requests. The experimental deeper search is invoked only by the diagnostic scripts.

1. Match the board, full FEN, starting position, move history, side, and legal played move. Apply the unchanged Phase 10A.1 same-target legal material search. For an attacked non-pawn, non-king target, require at least 300 cp of local loss and increased exposure of at least 300 cp relative to the pre-move position. A moved rook/queen capturing a minor has a 200 cp threshold for both. Examine up to four targets including bystanders. The pre-move comparison uses static exposure, not a legal pass. Equal exchanges, previously hanging material without sufficient increase, and a protected checking piece with no legal acceptance do not qualify.
2. Preserve scope. A search is bounded at 96 nodes, 10 capture plies and eight branches per target, with 16,384 shared nodes per classification of a game. An unresolved target supplies no positive evidence. Another established qualifying target can independently suffice. A witness gives the material outcome within that local model only.
3. Require a choice of moves. Require complete, non-truncated parent evidence, a search ID, engine identity/version, config ID, and white-POV integer cp or nonzero mate scores. Expected-score loss may be at most 0.017. Require an unrestricted root packet with at least two legal, distinct, contiguous ranks in mover-score order and the full requested MultiPV width (or all legal moves if fewer), all at its reported depth. The played and best scores and moves must agree with the assessment. A restricted best-versus-played pair cannot establish the runner-up.
4. Require rank one, mover expected score at least 0.35, and at least 0.10 expected-score advantage over the strongest observed alternative at that search. Expected score is the existing logistic with coefficient 0.00368208. Reject an alternative at or above 0.92. The best score itself can exceed 0.92. This admits a meaningful winning continuation and a drawing defensive resource. It excludes redundant wins. Mate scores map to signed 10,000 cp for the logistic. A losing mate fails viability. Two winning mate alternatives fail explicitly regardless of distance.
5. Enumerate legal acceptances on the selected target. Forced acceptance means every legal reply captures it. An eligible parent PV can supply an observed reply. A complete unrestricted child packet at the exact successor history and matching engine/config can report the best observed reply, accepting/refusing alternatives, and an engine mate score after an acceptance. A refusal leading an observed acceptance by more than 0.017 in opponent expected score supports inferiority of that observed acceptance only. A child best reply that puts the mover below 0.35 vetoes the award. A missing child leaves reply ranking uninvestigated. Complete qualifying parent evidence can still suffice.
6. Withhold Brilliant for insufficient evidence or material budget. An unscorable move remains unclassified. Otherwise the existing precedence continues through Great, Miss, eligible Book, and ordinary classification. The saved replay asserts equality of ordinary quality, Great and Miss assessments, Book membership, and expected-score loss for every row.

## Eight-game paired comparison

223 actual plies per configuration. Light uses depths 8/10 and up to four stage-two positions. Default uses depths 14/18 and up to 12. Both use MultiPV 3. Each cold run begins with a fresh pool per game. A warm run immediately repeats the same game on the same pool.

In each configuration 99 plies had at least one target examined, 28 had a resolved threshold-sized loss before the novelty requirement, nine established a new local concession, ten had unresolved material, and 204 had no new concession. These counts describe stages of the same screen. Five of nine established concessions missed near-best quality. The remaining four had compatible parent comparisons.

| Configuration | A v1.1 | B v1.2 | C shadow decisions if applied |
|---|---:|---:|---:|
| Light Brilliant | 2 | 0 | 1 |
| Default Brilliant | 2 | 1 | 1 |

A only invoked the screen on 145 light / 142 default near-best plies; four locally established concessions reached that screen and two survived the old prior-position and viability gates in each run. Both old awards (Opera Rxd7 and Légal Nxe5) fall back to Best under B. Opera Qb8+ additionally changes Great to Brilliant at default depth. At light depth B withholds on Qb8+ because Qb7 scores +841. Immortal Qf6+ has another mating move at both budgets. No other primary labels change in the paired replay. C records hypothetical decisions and returns the unmodified B rows to the report.

| Method | Light cold / warm seconds | Default cold / warm seconds | Light cold / warm physical queries | Default cold / warm physical queries |
|---|---|---|---|---|
| A historical run | 4.947 / 0.411 | 146.033 / 0.572 | 453 / 0 | 563 / 0 |
| B historical run | 5.237 / 0.452 | 146.428 / 0.603 | 453 / 0 | 563 / 0 |
| C historical run including shadow | 5.072 / 0.514 | 143.565 / 0.617 | 456 / 3 | 563 / 0 |
| B fresh instrumented run | 5.074 / 0.443 | 145.161 / 0.593 | 453 / 0 | 563 / 0 |

Fresh B, eight games summed: light cold 4,214,553 new nodes / 3,048 worker ms, default cold 185,670,944 / 144,118 ms. Both had zero cold cache hits. Warm light/default had 453/563 hits, zero physical queries, zero newly searched nodes and zero worker search time. The separate classifier added zero physical searches, nodes or engine time. Source timing counts time inside fresh worker searches, excluding cached result metadata. Original A/C logs do not record physical base nodes; their physical query counts were recorded directly. These wall times are individual runs and include scheduling noise.

Fixed-input replay of fresh B evidence, classifier time summed across eight games: light A/B 31.20/54.18 ms; default 30.54/54.55 ms. This gives about 23–24 ms additional local computation across eight games. A screens fewer plies. Wall time differences between independent full-game runs are not isolated measures of local CPU cost.

Shadow considers shallow parent searches (depth below 14) with an established material concession and margin/decisiveness/eligibility reason; it checks borderline (within 0.017 of 0.10) or unstable decisions. Sort by proximity, at most one unrestricted depth-12/80,000-node MultiPV search per candidate and four per game, nominal game budget 320,000 nodes. Use a deeper, complete iteration, excluding bound scores. The shadow worker has no result cache. Légal Nxe5 (67,117 nodes) and Opera Rxd7 (25,538) retained their rejection. Opera Qb8+ (7,539) cleared the significance gate, consistent with default and depth-19 analysis. Three physical probes cost 100,194 new nodes per light pass and approximately 77 ms cold / 75 ms warm; there were no default probes. One useful shallow correction in this sample does not establish a general benefit sufficient to enable production searches.

## Position evidence

Positive cp values in this table favor White. Root comparisons are independent unrestricted depth-19 observations. Labels are the actual light/default production results. Search scores have finite-depth uncertainty.

| Game/move | Parent FEN | Local evidence | Depth-19 best and alternative | Primary light / default |
|---|---|---|---|---|
| morphy_opera 10.Nxb5 | `rn2kb1r/p3qppp/2p2n2/1p2p1B1/2B1P3/1QN5/PPP2PPP/R3K2R w KQkq - 0 10` | Unresolved after cxb5. Off-target check evasion falls outside the material model. | Nxb5 +307, Bxf6 +90, Be2 +49 | best / great |
| morphy_opera 13.Rxd7 | `3rkb1r/p2nqppp/5n2/1B2p1B1/4P3/1Q6/PPP2PPP/2KR3R w k - 3 13` | New 200 cp. Nxd7 Bxd7+ Kxd7 is a local witness. Rxd7 and Qxd7 are also legal acceptances. Default margin 0.0671. | Rxd7 +548, Rd5 +437, Rd3 +379 | best / best |
| morphy_opera 14.Rd1 | `4kb1r/p2rqppp/5n2/1B2p1B1/4P3/1Q6/PPP2PPP/2K4R w k - 0 14` | 0. The apparent attacker has no legal capture on d1. | Rd1 +616, Qc3 +204, Bxf6 +189 | great / great |
| morphy_opera 16.Qb8+ | `4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16` | New 900 cp. Nxb8 is the only reply and Rd8# follows. Default margin 0.2468. | Qb8+ #+2, Qb7 +376, Qc3 +327 | best / brilliant |
| italian_tactical 7.Nc3 | `r1bqk2r/pppp1ppp/2n2n2/8/1bBPP3/5N2/PP3PPP/RNBQK2R w KQkq - 1 7` | 0. Bxc3+ bxc3 recovers the piece. | Bd2 +5, Nbd2 0, Nc3 -26 | book / book |
| immortal_game 9.Nf5 | `rnb1kb1r/p1pp1ppp/8/1B4qn/4Pp1N/3P4/PPP3PP/RNBQ1K1R w kq - 3 9` | 0. Qxf5 allows exf5. The target is defended. | Nf5 -77, g3 -270, g4 -387 | best / great |
| immortal_game 16.Nc3 | `rnb1kbnr/p2p1ppp/5q2/1p3N1P/4PBP1/3P1Q2/PPP5/RN3KR1 w kq - 1 16` | 0. Qxc3 allows bxc3; Qxf5 allows a pawn recapture. | Nc3 +260, Qg3 +111, d4 +67 | best / best |
| immortal_game 22.Qf6+ | `r1bk2nr/p2p1pNp/n2B4/1p1NP2P/6P1/3P1Q2/P1P1K3/q5b1 w - - 1 22` | New 600 cp. Nxf6 exf6 is the material witness. Nxf6 Be7# is the actual mating idea. Acceptance is optional; Qxf7 also mates. | Qf6+ #+2, Qxf7 #+4, Qf4 +499 | best / best |
| legals_mate 5.Nxe5 | `rn1qkbnr/ppp2p1p/3p2p1/4p3/2B1P1b1/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 5` | New 500 cp on d1. Refusal dxe5 is preferred. In a separate depth-19 restricted reply comparison dxe5 was +214 and Bxd1 allowed Bxf7+ Ke7 Nd5#. Default parent margin 0.0539. | Nxe5 +191, d4 +107, h3 +89 | best / best |

## Independent controls through the default pipeline

| FEN | Move | Local risk, cp | Parent evidence | Result |
|---|---|---:|---|---|
| `8/8/8/8/8/1q6/8/KB1k4 w - - 0 1` | Bc2+ | 300 | 0 cp vs Bd3 -2 mate | brilliant |
| `8/3R4/8/8/8/1qkn4/8/K7 w - - 0 1` | Rxd3+ | 200 | 0 cp vs Rc7+ -11 mate | brilliant |
| `8/3R4/8/8/8/1qk5/8/K7 w - - 0 1` | Rd3+ | 500 | 0 cp vs Rc7+ -279 cp | brilliant |
| `8/8/8/8/8/1q6/2k5/K3R3 w - - 0 1` | Rc1+ | 500 | not_near_best | blunder |
| `7k/8/5KQ1/8/8/8/8/8 w - - 0 1` | Qg7# | 0 | no_new_concession | best |

The bishop, exchange and rook offers above preserve a draw. In the rook examples Kxd3 stalemates and Kc4 permits Rxb3. The protected queen mate leaves no legal reply. The independent controls use ordinary production classification and real engine results. Policy tests separately use explicit synthetic packets to isolate threshold boundaries, child response scope, equivalent wins, search completeness and the fallback to Great. Old material fixtures (36) remain in place. The forced-recapture test and the exchange-French full game exercise ordinary trades. No fixture asserts that a nominal local loss alone establishes compensation.

## Reproduction and regression

From the engine service root with its requirements, Git history, and Stockfish 17.1 available:

- Run `python scripts/phase10a2a_games.py /tmp/brilliant-A --baseline`, then the same command with directory B and no flag, then directory C and `--shadow`. Each invocation writes cold local evidence and prints cold/warm measurements. The baseline flag replays the pinned classifier and its inherited constants; the current wrapper still reports the current package methodology identifier.
- Run `python scripts/phase10a2a_compare.py /tmp/brilliant-B` to replay both classifiers on identical plies and emit detailed per-position evidence and hypothetical probes. Use only locally produced pickle files.
- Run `python scripts/phase10a2a_controls.py` for the five real-engine controls.
- Run `python -m pytest -q` under the engine service and under the shared schema package. Final engine result: 685 passed, including architecture, exchange, screening, Brilliant, comparison/budget controls and full-game tests. Schema: 76 passed, 38 live HTTP tests skipped because CONTRACT_BASE_URL was unset. The older 682-test log has no commit or diff fingerprint and predates the final evidence checks.

Limitations include finite-depth ranking, local-only exchange scope, partial child reply coverage and a small unblinded development sample. Great refinement should independently examine exceptional non-sacrificial choices and alternative comparability, preserving the material and Brilliant evidence already available.

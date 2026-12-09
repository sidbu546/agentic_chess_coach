# Phase 10A.1 material exchange evidence

The Core entry point is `rules.exchange.evaluate_exchange(board, target)`. The
board is the position following the proposed move, with the accepting side to
move. Results use the target owner's nominal inventory perspective. The Game
Review consumer subtracts the owner's **pre-move** inventory so material already
obtained by the move counts. Nominal P/N/B/R/Q values are 100/300/300/500/900.

## Method selection

| Approach | Engineering cost and scope |
|---|---|
| Conventional SEE | A threshold/swap-list implementation is cheap per query. Reimplementing pins, kings, x-rays and promotions alongside the rules library increases correctness and maintenance costs. |
| Legal target exchanges | Small internal Python primitive. Legal generation, push/pop, material convention and replay already exist. Branches include all possible legal accepting/recapturing pieces up to explicit limits. Provides directly replayable evidence. |
| Material-only capture quiescence | Can recover material on another square. Increased branching, check-evasion policy and unattributed simultaneous threats complicate a cheap sacrifice gate. Deferred. |
| Existing engine PV | Already available for candidate moves. A single illustrative reply neither enumerates acceptances nor proves the material result. |
| Root-restricted engine comparison | Useful for comparing acceptance versus declining and checking compensation. Additional engine cost belongs in selective downstream investigation. |

Reference inspection used En Croissant revision `b2d38a3bf466ab0ba2d7ce341276270a3d01e36f`
(`src-tauri/src/chess.rs`, material-scored legal capture search, and
`src/utils/score.ts`, combination with candidate scores). The local Stockfish
17.1 `position.cpp` implements threshold SEE and `search.cpp` uses engine
evaluation in quiescence. Neither GPL implementation was incorporated. The new
implementation invokes existing python-chess interfaces and requires no UCI
protocol change or engine process.

## Local model

A side may stop **only** if there is a legal alternative to the target capture.
Stopping terminates this abstraction at current inventory, without adding an
illegal null move to the witness. Off-target counterplay is unvalued. In check,
a quiet legal escape can terminate the exchange. If an off-target material-changing
evasion competes with target captures, the result is unresolved. If a deeper
exchange line requires leaving the target to evade check, the result is also
unresolved. At the initial acceptance node, no legal capture is a definitive
answer to the acceptance question, including in mate or stalemate. Terminal
inventory is not a game-outcome score. Repetition and draw claims are outside
this local model.

Moves and recaptures, including king moves and all promotions, must be legal.
En passant can take the target on a different square; continuation follows the
capturing pawn. Individual branches may reveal later x-rays. Favorable captures
are ordered by nominal attacker value with UCI tie-breaking. Alpha-beta minimax
can discard dominated branches. A witness shows one optimal local line, with a
balance after each capture. Completeness concerns the supported model only.

Hard limits: 10 capture plies, 8 branches per node, 96 nodes per query, 4
nonpawn/nonking screening targets per move, and 16,384 nodes shared across the
classification pass for a game. Each target can additionally require one prior
exposure query. Worst-case local branching is exponential in depth, bounded
by the node cap. Active search memory is proportional to depth times branching.
Search uses push/pop and restores the caller's board. No local search memoization.
Structural cutoffs yield no score or witness. A missing root acceptance list
means the node budget was empty before legal generation.

## Initial consumer

Game Review examines attacked moved pieces and bystanders. A concession must
be meaningful after accounting for original captures and promotions. If the
piece was already attacked, an opponent-to-move *static comparison* on its prior
square estimates pre-existing exposure. The comparison clears en passant and
rejects invalid comparison positions. It is never appended as actual game
history. The increase itself must reach the existing material threshold. The
first proven target suffices for an existential material offer; this does not
rank all targets or sum mutually exclusive losses. Prior-turn uncertainty,
unresolved forced lines and budget limits cannot award material eligibility.

The output separates the material result, novelty and the pre-existing
expected-score gates. Good overall candidate evaluation still cannot explain
compensation or prove acceptance is best. The report methodology is
`knightlife.game_review.v1.1`; the accuracy methodology is unchanged.

## Development diagnostics

Use the service Python environment. Run `scripts/phase10a1_material.py` for the
fixture comparison and `scripts/phase10a1_games.py` with `STOCKFISH_PATH` set
for full games. Both load the old screen from the pinned takeover Git commit.
The engine diagnostic uses depth 8/10, three lines, four deepening positions,
one worker and 64 MB hash. Old/new cold runs start fresh search pools; warm
runs reuse each corresponding pool. Cold refers to the engine/search cache
only. OS and opening-catalog caches need not be cold. The direct A/B classification
then reuses the exact same stored ply evidence. Per-game local times measure
the accumulated screen calls only. Times are machine-specific observations.

The local oracle independently enumerates the full legal move list, copies a
board per child and evaluates all alternatives without pruning. Tested on the
fixtures and a seeded 200-ply independent walk. None of these diagnostics use
the frozen formal evaluation set. The table below uses net material relative
to the original mover before the proposed move. Every row requires separate
evidence for whole-position soundness. A blank witness denotes no capture or an
optimal decline; an unresolved row has no established numerical result.

| Fixture / FEN | Move / target | Expected / actual cp | Old → new candidate | Local status | Witness |
|---|---|---:|---|---|---|
| pinned `4k3/4b3/8/3N4/8/8/8/K3R3 w - - 0 1` | Nf6+ / f6 | 0 / 0 | 1 → 0 | exact_local | — |
| equal_knights `7k/8/2n5/8/3P4/5N2/8/K7 w - - 0 1` | Ne5 / e5 | 0 / 0 | 1 → 0 | exact_local | 1...Nxe5 2. dxe5 |
| minor_gift `4k3/8/8/1n6/8/8/4N3/4K3 w - - 0 1` | Nc3 / c3 | -300 / -300 | 1 → 1 | exact_local | 1...Nxc3 |
| rook_gift `7k/8/2p5/8/8/8/8/K2R4 w - - 0 1` | Rd5 / d5 | -500 / -500 | 1 → 1 | exact_local | 1...cxd5 |
| queen_gift `7k/8/2p5/8/8/8/8/K2Q4 w - - 0 1` | Qd5 / d5 | -900 / -900 | 1 → 1 | exact_local | 1...cxd5 |
| exchange_sac `7k/8/2p5/3b4/8/8/8/K2R4 w - - 0 1` | Rxd5 / d5 | -200 / -200 | 1 → 1 | exact_local | 1...cxd5 |
| rook_trade `7k/8/2p5/3r4/8/8/8/K2R4 w - - 0 1` | Rxd5 / d5 | 0 / 0 | 0 → 0 | exact_local | 1...cxd5 |
| queen_trade `7k/8/2p5/3q4/8/8/8/K2Q4 w - - 0 1` | Qxd5 / d5 | 0 / 0 | 0 → 0 | exact_local | 1...cxd5 |
| king_accept `8/8/4k3/8/8/8/8/K2R4 w - - 0 1` | Rd5 / d5 | -500 / -500 | 1 → 1 | exact_local | 1...Kxd5 |
| protected_king `8/8/4k3/8/2P5/8/8/K2R4 w - - 0 1` | Rd5 / d5 | 0 / 0 | 1 → 0 | exact_local | — |
| two_acceptors `7k/8/2p1p3/8/8/8/8/K2R4 w - - 0 1` | Rd5 / d5 | -500 / -500 | 1 → 1 | exact_local | 1...cxd5 |
| xray `3r3k/3r4/8/3p4/2P5/8/8/K2R4 w - - 0 1` | Rxd5 / d5 | 0 / 0 | 1 → 0 | exact_local | 1...Rxd5 2. cxd5 Rxd5 |
| displaced_defender `7k/8/2p5/3Q4/2P5/8/8/K7 w - - 0 1` | c5 / d5 | -900 / -900 | 0 → 0 | exact_local | 1...cxd5 |
| uncovered_attack `7k/8/8/r2N2Q1/8/8/8/1K6 w - - 0 1` | Ne3 / g5 | -900 / -900 | 0 → 1 | exact_local | 1...Rxg5 |
| existing `7k/8/2p5/3Q4/8/8/8/K7 w - - 0 1` | Kb1 / d5 | -900 / -900 | 0 → 0 | exact_local | 1...cxd5 |
| promotion `7k/P7/8/8/8/8/8/K7 w - - 0 1` | a8=Q+ / a8 | 800 / 800 | 0 → 0 | exact_local | — |
| underpromotion `7k/P7/8/8/8/8/8/K7 w - - 0 1` | a8=N / a8 | 200 / 200 | 0 → 0 | exact_local | — |
| promotion_capture `1r5k/P7/8/8/8/8/8/K7 w - - 0 1` | axb8=N / b8 | 700 / 700 | 0 → 0 | exact_local | — |
| ep_accept `7k/8/8/8/3p4/8/4P3/K7 w - - 0 1` | e4 / e4 | -100 / -100 | 0 → 0 | exact_local | 1...dxe3 |
| ep_original `7k/8/2p5/3pP3/8/8/8/K7 w - d6 0 1` | exd6 / d6 | 100 / 100 | 0 → 0 | exact_local | — |
| checkmate `7k/8/5KQ1/8/8/8/8/8 w - - 0 1` | Qg7# / g7 | 0 / 0 | 1 → 0 | exact_local | — |
| stalemate `7k/8/5K2/6Q1/8/8/8/8 w - - 0 1` | Qg6 / g6 | 0 / 0 | 0 → 0 | exact_local | — |
| forced_check_accept `6k1/5ppp/8/8/8/8/8/K5R1 w - - 0 1` | Rxg7+ / g7 | -400 / -400 | 1 → 1 | exact_local | 1...Kxg7 |
| changed_exposure `7k/8/8/3Q3r/2P5/8/8/K7 w - - 0 1` | c5 / d5 | -900 / -900 | 0 → 1 | exact_local | 1...Rxd5 |
| repeated_exposure `7k/8/1p2p3/2Q5/8/8/8/K7 w - - 0 1` | Qd5 / d5 | -900 / -900 | 1 → 0 | exact_local | 1...exd5 |
| alternative_recaptures `7k/8/2n5/8/3P1P2/5N2/8/K7 w - - 0 1` | Ne5 / e5 | 0 / 0 | 1 → 0 | exact_local | 1...Nxe5 2. dxe5 |
| black_offer `7k/8/8/8/8/2P5/K7/3r4 b - - 0 1` | Rd4 / d4 | -500 / -500 | 1 → 1 | exact_local | 2. cxd4 |
| cross_square_recovery `k7/6q1/2p5/8/8/8/1B6/3R3K w - - 0 1` | Rd5 / d5 | -500 / -500 | 1 → 1 | exact_local | 1...cxd5 |
| ep_recapture `7k/2p5/8/3pP3/8/8/8/K7 w - d6 0 1` | exd6 / d6 | 0 / 0 | 0 → 0 | exact_local | 1...cxd6 |
| capture_with_promotion `7k/8/8/8/8/8/pR6/7K w - - 0 1` | Rb1 / b1 | None / None | 1 → 0 | unresolved | — |
| morphy_opera18 `rn2kb1r/p3qppp/2p2n2/1p2p1B1/2B1P3/1QN5/PPP2PPP/R3K2R w KQkq - 0 10` | Nxb5 / b5 | None / None | 0 → 0 | unresolved | — |
| morphy_opera24 `3rkb1r/p2nqppp/5n2/1B2p1B1/4P3/1Q6/PPP2PPP/2KR3R w k - 3 13` | Rxd7 / d7 | -200 / -200 | 1 → 1 | exact_local | 13...Nxd7 14. Bxd7+ Kxd7 |
| morphy_opera30 `4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16` | Qb8+ / b8 | -900 / -900 | 1 → 1 | exact_local | 16...Nxb8 |
| immortal_game42 `r1bk2nr/p2p1pNp/n2B4/1p1NP2P/6P1/3P1Q2/P1P1K3/q5b1 w - - 1 22` | Qf6+ / f6 | -600 / -600 | 1 → 1 | exact_local | 22...Nxf6 23. exf6 |
| decline_better `7k/8/8/4q3/8/3P4/4P3/1K6 w - - 0 1` | e4 / e4 | 0 / 0 | 0 → 0 | exact_local | — |
| accepting_promotion `7k/8/8/8/8/7K/pR6/8 w - - 0 1` | Rb1 / b1 | -1300 / -1300 | 1 → 1 | exact_local | 1...axb1=Q |

| Workload (1,800 timings each) | Median µs | p95 µs | Max µs |
|---|---:|---:|---:|
| old_screen | 15.29 | 17.25 | 42.29 |
| new_screen | 65.40 | 178.42 | 480.67 |
| core | 44.38 | 128.08 | 356.33 |

36 roots visited 95 nodes (95 legal capture queries, 61 legal capture edges), maximum 16 nodes and depth 4. Two roots were unresolved on check-evasion scope. None exhausted default budgets. Explicit node, depth, branch and shared-game exhaustion controls passed. On the 34 locally resolved fixtures, old/new false material candidates were 7/0 and true candidates 13/15. One additional old candidate was unresolved. No UCI calls were made by either material screen.

| Game | Plies | Raw old/new | Raw unresolved | Brilliant old/new | Cold s old/new | Warm s old/new | Cold UCI each | Added local ms |
|---|---:|---|---:|---|---|---|---:|---:|
| scholars_short | 7 | 1/0 | 0 | 0/0 | 1.4461/0.2026 | 0.0099/0.0101 | 22 | 0.077 |
| quiet_ruylopaz | 20 | 0/0 | 0 | 0/0 | 0.3102/0.3292 | 0.025/0.0259 | 29 | 0.445 |
| italian_tactical | 29 | 3/1 | 1 | 1/0 | 0.4336/0.4294 | 0.0463/0.0471 | 47 | 1.198 |
| morphy_opera | 33 | 7/2 | 1 | 2/1 | 0.4414/0.4569 | 0.0539/0.0561 | 57 | 2.451 |
| quiet_strategic_60 | 60 | 7/4 | 5 | 0/0 | 1.0106/0.9868 | 0.1466/0.1479 | 152 | 0.414 |
| immortal_game | 45 | 5/1 | 2 | 2/0 | 0.6437/0.6203 | 0.0847/0.0864 | 81 | 1.722 |

Across these games, all warm UCI counts were zero. The two cold implementations made the same number of physical UCI searches in each game. Raw signals include unviable or already winning positions; final gated screen candidates and Brilliant counts coincided on this sample. Of the gated positions, only Opera 10.Nxb5 was unresolved. Report label removals concern local material or novelty evidence, not a human assessment of move quality.

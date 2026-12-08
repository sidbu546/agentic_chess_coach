# Puzzle solving · Think64 2026-12-08, Claude 2026-11-24

104 Lichess puzzles · graded by python-chess against the known solution · chess API: services/chess-engine with Stockfish 17.1 (think64)

| System | Solved | 95% CI | First move | Illegal move | Fake mate | $/answer | $/solved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| think64 | 84/104 (81%) | 72%–87% | 100% | 0% | 0% | $0.064 | $0.080 |
| claude-image | 62/104 (60%) | 50%–68% | 79% | 12% | 4% | $0.123 | $0.206 |

## By difficulty (Lichess rating) and type

| System | 600-1200 | 1200-1600 | 1600-2000 | 2000-2600 | Mate | Other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| think64 | 22/26 | 24/26 | 18/26 | 20/26 | 45/52 | 39/52 |
| claude-image | 21/26 | 19/26 | 11/26 | 11/26 | 36/52 | 26/52 |

## Head to head (puzzles only one of the two solved)

| A | B | puzzles both answered | only A solved | only B solved | p (McNemar) | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| think64 | claude-image | 104 | 25 | 3 | < 0.001 | **think64 better** |

## By type (head to head)

| Type | Think64 | Claude | only Think64 solved | only Claude solved | p |
| --- | ---: | ---: | ---: | ---: | ---: |
| mate | 45/52 | 36/52 | 10 | 1 | 0.0117 |
| other | 39/52 | 26/52 | 15 | 2 | 0.0023 |

Answers with an illegal move: Think64 0, Claude 12 (p = 0.0005)

False checkmate claims: Think64 0, Claude 4 (p = 0.125)

Solved = every move of the solver matches the Lichess solution (another mating move also counts). First move = the key move only. Illegal move / Fake mate = share of answers whose FINAL line contains an illegal move / a '#' that is not checkmate. p < 0.05 means the difference is unlikely to be luck.

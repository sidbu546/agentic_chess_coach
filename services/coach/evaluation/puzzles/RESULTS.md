# Puzzle solving: Think64 vs Claude Opus 5.5

**Question:** is Think64 better at solving chess puzzles than a general-purpose model given a picture
of the board, the way a player would ask Claude?

**Answer:** yes. Think64 solves 81% of the puzzles against Claude's 60%, a difference that is very
unlikely to be luck (p < 0.001). It gets every first move right, never plays an illegal move or claims
a false checkmate, and costs 2.6× less per solved puzzle.

## Setup

- **104 Lichess puzzles** (CC0), fixed in [puzzles.json](puzzles.json): 4 difficulty bands from 600 to 2600,
  each with 13 checkmate and 13 non-mate ("win material") puzzles. Only well-tested puzzles
  (1,000+ plays, stable rating), at most 3 moves for the solver.
- **Think64**: the full system as the web app runs it: the coach (GPT-6.2 Sol, deep tier) with chess
  tools and claim checking, on the chess service with **Stockfish 17.1**.
- **Claude**: Claude Opus 5.5, high effort, given a picture of the board drawn from the solver's side
  with the last move highlighted.
- Both get the **same question** and must end with `FINAL: <moves>`. **python-chess grades every
  answer against the known Lichess solution**, so neither system nor any model judges the answers.

## Results

| | **Think64** | **Claude Opus 5.5 (picture)** | Real difference? |
| --- | ---: | ---: | --- |
| **Solved, all 104** | **84 (81%)** | 62 (60%) | ✅ **Think64** (p < 0.001) |
| **Checkmate puzzles (52)** | **45 (87%)** | 36 (69%) | ✅ **Think64** (p = 0.012) |
| **Non-mate puzzles (52)** | **39 (75%)** | 26 (50%) | ✅ **Think64** (p = 0.002) |
| First move right | **100%** | 79% | ✅ **Think64** |
| **Answers with an illegal move** | **0** | 12 | ✅ **Think64** (p < 0.001) |
| False "checkmate" claims | **0** | 4 | Too few cases to prove |
| **Cost per answer** | **$0.064** | $0.123 | About half |
| Cost per solved puzzle | **$0.080** | $0.206 | **2.6× cheaper** |

95% confidence intervals for solved: Think64 72–87%, Claude 50–68%. p-values are exact McNemar tests
on the puzzles only one of the two solved: Think64 solved 25 that Claude missed, Claude solved 3 that
Think64 missed.

### By difficulty (Lichess puzzle rating)

A puzzle's rating is computed like a player's: a 1500 puzzle is solved about half the time by 1500-rated players.

| | 600–1200 | 1200–1600 | 1600–2000 | 2000–2600 |
| --- | ---: | ---: | ---: | ---: |
| Level | Beginner | Club player | Strong club player | Expert to master |
| **Think64** | **22/26** | **24/26** | **18/26** | **20/26** |
| Claude | 21/26 | 19/26 | 11/26 | 11/26 |

### By area tested (Lichess puzzle themes)

| Area | Category | Puzzles | Think64 | Claude | Real difference? |
| --- | --- | ---: | ---: | ---: | --- |
| **Game phase** | Opening | 13 | 9 | 9 | Tie |
| | Middlegame | 47 | **40** | 26 | ✅ Think64 (p < 0.001) |
| | Endgame | 44 | **35** | 27 | ✅ Think64 (p = 0.008) |
| **Goal** | Checkmate | 52 | **45** | 36 | ✅ Think64 (p = 0.012) |
| | Win decisively | 30 | **21** | 15 | Think64 ahead, not proven (p = 0.07) |
| | Gain an advantage | 22 | **18** | 11 | ✅ Think64 (p = 0.039) |
| **Length** | 1 move | 6 | 6 | 6 | Tie |
| | Short (2 moves) | 70 | **54** | 43 | ✅ Think64 (p = 0.013) |
| | Long (3+ moves) | 28 | **24** | 13 | ✅ Think64 (p = 0.001) |

## Example: where the general-purpose model fails

Puzzle `1fx8b` (rating 2093, Black to move, mate in 3):

- **Claude:** `FINAL: Qh4#`. It claims checkmate with a move that is **not legal**, because it misread the picture.
- **Think64:** `Rh3+ gxh3 Qf3+ Kh2 Qxh3#`, the full solution, with every move and the final mate checked by the chess service.

## What we learned

1. **The deeper the puzzle, the bigger the gap.** Both solve the one-move puzzles; on long puzzles
   Think64 solves 24 of 28 against Claude's 13, and on 2000+ rated puzzles 20 against 11.
2. **Grounding beats a stronger model alone.** Think64 reads the real board, Stockfish finds and
   checks the best moves, and the rules engine refutes any line that is illegal or doesn't mate.
   Claude has to see the board in a picture and calculate on its own.
3. **No false chess facts.** 12 of Claude's answers had an illegal move and 4 claimed a false mate;
   Think64 had none. For a coach, one confident wrong "checkmate" teaches the player something false.
4. **Better and cheaper:** $0.080 against $0.206 per solved puzzle.
5. **Where Think64 still misses:** in all 7 missed checkmate puzzles it found the right first move and
   a real mate, but against a different defence than the Lichess solution, which the grader counts as
   unsolved (for both systems alike).

## Reproduce

```bash
# chess service with Stockfish running on :8064 (see the root README)
cd services/coach && set -a && source .env.local && set +a
export OPENAI_API_KEY=... ANTHROPIC_API_KEY=...
.venv/bin/python -m evaluation.puzzles.run --systems think64,claude-image \
  --chess-url http://127.0.0.1:8064 --sol-model gpt-6.2-sol      # ≈ $20; asks before spending
```

Think64 was run on 2026-12-08 and Claude on 2026-11-24 (same puzzles, pictures, question and grader).
Model answers vary between runs, so expect a few points of difference on a re-run.

**Raw results:** [results-104.md](results-104.md) (the generated report) and [results-104.json](results-104.json)
(all 208 answers: each system's full reply, its FINAL line, the grade and the cost per puzzle).

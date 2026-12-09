# Think64 evaluation results

Automatic tests of the full system (coach with GPT-6.2 Sol + chess service with Stockfish 17.1), run
on 2026-12-08. No human ratings are involved. Puzzle solving is reported separately in
[puzzles/RESULTS.md](puzzles/RESULTS.md).

## 1. Fit to player rating

**Question:** does the coach adapt its answers to who is asking?

The same 10 questions (best move, pins, mate in one, a blunder, a game review, material, pawn
structure…) are asked by players rated 800, 1500 and 2200. Only the rating in player memory changes;
explanation depth stays "normal". Every answer is scored automatically.

| Player rating | Words | Reading grade | Answers with jargon | Moves mentioned | Longest line | Wrong chess claims |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **800** (beginner) | 63 | 2.9 | **0/10** | 4.9 | 1.0 | **0** |
| **1500** (intermediate) | 63 | 4.2 | 0/10 | 5.5 | 1.3 | **0** |
| **2200** (advanced) | 58 | 3.5 | 1/10 | **6.6** | **1.8** | **0** |

| Check | Result |
| --- | ---: |
| Beginner answers avoid jargon and engine numbers | ✅ 10/10 |
| Advanced answer is at least as concrete as the beginner answer (moves mentioned) | ✅ 10/10 |
| No wrong chess claim at any level | ✅ 30/30 |
| Beginner answer is easier to read than the advanced answer (same question) | ➖ 5/10 |
| Beginner answers explain moves in words, e.g. "Nf3 (knight to f3)" | ❌ 4/10 |

**What it shows:**

- **It adapts in depth and vocabulary.** Stronger players get more moves and longer lines (a 2200
  player gets `4...Bc5 5.c3 d6 6.O-O`; a beginner gets one move and its reason), and terms such as
  "tempo" appear only for advanced players.
- **Simpler answers never cost correctness:** 0 refuted claims in 30 answers.
- **Weak spot:** for beginners, move notation such as `5.dxe4` is not translated into words.
- Reading grade = Flesch-Kincaid school grade of the text, move notation ignored. All levels read at
  grade 3–4, so answers are already simple for everyone.

Cost: $0.03 per answer, $0.94 in total.

## 2. Playing strength

**Question:** how strong does Think64 play when it chooses every move itself?

Think64 played 12 full games against Stockfish 17.1 limited to fixed strength levels (UCI_Elo
2000, 2500, 3000), 4 games per level with colours alternating. Every move, the coach was asked what it
plays, as a player would ask in the web app. Stockfish had 0.1 s per move.

| Stockfish level | Games | Think64 score | Wins / draws / losses |
| ---: | ---: | ---: | --- |
| **2000** | 4 | **4/4** | 4 / 0 / 0 |
| **2500** | 4 | **4/4** | 4 / 0 / 0 |
| **3000** | 4 | **3.5/4** | 3 / 1 / 0 |

**Total: 11.5 / 12.** Every win was by checkmate. The one draw was a level 160-move game. In about
485 moves the coach never gave an unusable or illegal move.

**What it shows:**

- **Think64 plays above 3000 on Stockfish's own scale.** This is a computer-chess scale (CCRL), not a
  FIDE or Lichess rating, and with 12 games the exact level above 3000 can't be pinned down.
- **The strength comes from the system, not the language model alone.** The coach analyses with full
  Stockfish (depth 20 for advanced players) through the chess service and follows that analysis
  faithfully; the opponent was a strength-limited Stockfish with 0.1 s per move.

Cost: $12.02 for 12 games.

## Reproduce

```bash
# chess service with Stockfish running on :8064 (see the root README)
cd services/coach && set -a && source .env.local && set +a
export OPENAI_API_KEY=...
.venv/bin/python -m evaluation.levels --chess-url http://127.0.0.1:8064 --model gpt-6.2-sol          # ≈ $1
.venv/bin/python -m evaluation.strength --chess-url http://127.0.0.1:8064 --model gpt-6.2-sol \
  --stockfish ../chess-engine/third_party/stockfish/stockfish-macos-m1-apple-silicon \
  --elos 2000,2500,3000 --games 4                                                                   # ≈ $12
```

**Raw results:** [levels-results.json](levels-results.json) (all 30 answers with their scores and
checked claims) and [strength-results.json](strength-results.json) (all 12 games, with PGN).

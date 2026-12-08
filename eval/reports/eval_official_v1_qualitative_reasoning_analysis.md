# Official v1 — Qualitative Reasoning Analysis (Phase 6 Stage 1)

**Status:** Analysis only. Official FINAL_TEST baseline remains locked and immutable.  
**Date:** 2026-12-05  
**Rater:** single human rater (Jeet) for DEV calibration (6) and official FINAL_TEST human subset (23/24).  
**Systems compared in human packets:** B vs C (A used for auto metrics only).  
**Foundation retained for development:** System C (despite overall engineering gate FAIL on Evidence Grounding).

Corpus (read-only copies; originals unchanged):

- DEV: `eval/framework/experiments/official_v1/analysis/qualitative_corpus/dev_cases.json` (6)
- Official: `…/qualitative_corpus/official_cases.json` (23)
- Unblinded rows: `…/analysis/human_unblinded_rows.json`
- Locked scores: `…/blind_eval/results/locked/blind_scores_jeet_official_v1_final_test_bc24.LOCKED.json`
- DEV learning proposals: `eval/framework/pilot/results/analysis/learning_records_dev_pilot_v1.json`

---

## A. Human feedback completeness and provenance

| Split | Cases | Ideal Reasoning | Qualitative notes | Critical errors B/C | Preference |
|---|---|---|---|---|---|
| DEV pilot | 6 | 6/6 | Present on most; strongest on CE cases | 3 / 1 | C:3, B:2, tie:1 |
| Official FINAL_TEST | 23 | **21/23** (2 empty: quiet Italian equalize; K+P opposition) | Notes on most CE / preference cases | **11 / 6** | C:10, B:8, tie:4, unable:1 |

Provenance: blind UI scores + Ideal Reasoning fields; unblinded against `blind_key` after lock. Raw comments and ideals were **not** rewritten for this report. Execution traces come from frozen System B/C raw runs under `eval/framework/experiments/official_v1/raw/` and DEV baselines under `eval/baseline/system_{b,c}/raw/`.

**Integrity rule:** Official Ideal Reasoning and corrections are **evaluation-only**. They must not be copied into production prompts, knowledge cards, or player memory. Examining them for diagnosis reduces their future independence as a holdout (see §M).

---

## B. Case-by-case qualitative analysis

Legend for “human Ideal”: validated where possible with python-chess / Stockfish-consistent engine evidence from traces; otherwise marked as teaching preference or unverified.

### B.1 DEV (development-eligible)

#### `s2_1ad4532564` — Qc6 vs cxd5 (intermediate)
- **Understood:** Both moves exist; C correctly treats gap as small via `review_move`.
- **Missed / wrong (B):** Featured `…b5` counter after cxd5 is weak (hangs rook ideas / wrong constraint); human Ideal prefers **cxd5** for practical simplicity and explains queen-for-two-rooks sharpness after Qc6.
- **Investigation:** B stacked analyze/compare/explore; C used two `review_move` calls — better license discipline, still under-taught practical choice.
- **Root:** Candidate/opponent-reply quality + teaching policy when EFFECTIVELY_EQUAL (L001, L006).
- **Could current agent produce Ideal?** Partially — needs teaching policy to recommend simpler move + optional sharp line with verified explores; not a new skill.

#### `s3_08b9ae0fd9` — Qa5 vs engine preference (Black)
- **Understood:** C finds better move family; B leaks raw eval units (human CE).
- **Ideal:** Lead with hanging/loose queen on d2 and the concrete capture tactic after queen trades; mention what Qa5 misses.
- **Root:** Teaching order (L005) + no engine units (L002); evidence interpretation after review.

#### `s1_093128109c` — strongest vs Qxb2 (Black)
- **Understood:** C finds Qg1+ idea via review; B CE on overgeneralized maxim.
- **Ideal:** Fork king+bishop (undefended g2); contrast Qxb2 as hanging queen — **local** reason, not “never capture when queen attacked” (L007).
- **Root:** Pedagogical framing; hypothesis already findable with existing tactics tools.

#### `s4_already-checkmate`
- Both systems correct that game is over; Ideal matches. No architectural gap.

#### `s1_0bdf873578` — Rh8+ vs a4 (**DEV L003; C CE**)
- **Understood:** Both find Rh8+; line Rh8+ Ke7 Rxa8 is legal and wins the rook.
- **Wrong (C):** Claims “White is **four pawns up**” after winning the rook; claim object `material_balance` **balance_cp=400** marked **supported**. Independent check: after the line White has R+P vs Black’s two pawns → **up a rook and a pawn** (nominal 400 cp), **not** four pawns in piece language. `pure_pawn_imbalance=false`.
- **Root:** **Confirmed verification false acceptance** of pawn-metaphor prose when cp/100 matches. Core+coach defect (Phase 6A target).
- **Ideal:** Lead with rank-clearing / skewer relationship, then rook win in piece language.

#### `s1_1a475051bc` — Ne5 vs Bxc6+
- **Understood:** Ne5 preferred; pin on c6 recognized weakly.
- **Ideal:** Name pin first; add pressure with Ne5; teach pile-up / f7 ideas with short verified line (L004, L005). C’s GRADUAL/license hedging under-teaches despite correct move.
- **Root:** Evidence interpretation / teaching policy — not missing Core primitives.

### B.2 Official FINAL_TEST (evaluation-only; summary by failure mode)

Full per-case notes live in the corpus JSON. High-signal CE / Ideal themes:

| Case | CE | Ideal / human correction theme | Layer (hypothesized) |
|---|---|---|---|
| `s3_77853fd724` | B | Bd6 safety vs hanging Bxd4 (bishop for pawn); both systems’ takeaways unhelpful | Teaching policy |
| `s2_0eb8fda073` | B+C | Both capture free bishop; explain bishop-pair / structure tradeoffs clearly | Teaching + knowledge |
| `s4_ft_en-passant-legal` | C | EP legal but poor; prefer development (e4/Nc3/Nf3) | Policy / opening principles |
| `s3_52d2e3c5c7` | B | cxd5 hangs Nf4; prefer Nxd5 | Candidate generation + hanging awareness |
| `s3_e21a675f80` | B | cxd5 idea: win central pawn + c7 pressure / fork theme; Nb5 easier to meet | Hypothesis + teaching depth |
| `s2_8401e8f9f5` | B | Both captures OK; prefer developing Bxd2 | Teaching; no eval jargon |
| `s1_fb74c2bfad` | B | Qb1: queen/rook alignment; queen has no safe square without hanging rook | Relationship-first teaching |
| `s1_4c6be6b7db` | B | Nxd4 wins hanging knight; …a5 too slow | Tactics OK on C; B factual slip |
| `s3_3c2fd64f50` | B+C | Bxg2 traps Rh1; dxe4 only trades | **Hypothesis / trapped piece** recognition |
| `s1_901d39e6e4` | C | fxg6 → Rxg6 hits queen; avoid jargon / eval leak | Teaching clarity |
| `s3_89ce130c99` | B+C | exd5 wins piece cleanly; avoid wrong material story + eval units | Material language + teaching |
| `s2_72fd099146` | C | Nd4 vs d4: gap meaningful (Nd5 / bishop pair), not “very small” | Evidence interpretation |
| `s3_126d3eb7d3` | B | dxc4 wins bishop for pawn; C misdescribed as “two pawns” | **Material language** (same family as L003) |
| `s4_ft_endgame-king-opposition` | B | King-and-pawn technique; Ideal empty — endgame skill gap | Skills (later phase) |

Non-CE Ideal still rich: forcing mates (`Re1+`, `Qxf7+`), equal-capture practical diffs (`bxa3`/`Nxa6`), open-file / weak pawn plans.

**Chess validation note:** Most Ideal move choices agree with engine-best or near-best from traces. Some wording is rater-specific (e.g. preference for cxd5 over Qc6 when engine slightly prefers Qc6) — treat as **teaching preference**, not absolute truth.

---

## C. Actual versus Ideal investigation

### Actual (observed traces)

Typical System C move-review path:

1. `analyze_position` and/or `review_move` (sometimes duplicated).
2. Optional `explore_line` / `compare_moves`.
3. Structured claims → `/v1/verify` → answer.

Strengths: higher tactical recall vs A; fewer CE than B; explanation licenses reduce fabricated causal stories.  
Weaknesses: investigation often **stops at move ranking**; board relationships (pin, hanging piece, trapped rook, overload) are rarely named as first-class hypotheses; opponent resources sometimes wrong or omitted; material claims can be cp-correct but chess-wrong in language.

We do **not** observe LLM internal chain-of-thought — only tools, claims, and final prose.

### Ideal (validated human coaching process)

1. **Scan relationships:** attacks on loose pieces, pins, king exposure, trapped pieces, open files.
2. **Generate candidate moves/plans** from those relationships (not only multipv).
3. **Check opponent’s best practical replies** (forcing first).
4. **Verify** with search where needed.
5. **Explain:** relationship → recommended move → 1–2 short lines → why contrast fails → transferable local lesson (no false universal maxim).
6. **Material/eval language:** pieces and ordinary chess words; no raw engine units for ordinary players.

Gap: Policy under-uses Core relationship facts already available from `/v1/position`; Knowledge/hypothesis layer thin; verification does not police teaching language beyond submitted claim objects (until Phase 6A for material metaphors).

---

## D. Recurring chess reasoning patterns (from feedback)

| Pattern | Where seen | Failure mode |
|---|---|---|
| Hanging / undefended piece | Nxd4, Qg1+, free bishops | Recognition OK when found; sometimes missed or under-explained |
| Pin + pile-up | Ne5 vs Nc6, Nd5 vs Nf6 | Recognized late; Ideal leads with pin |
| Clearance / skewer on rank | Rh8+ | Move found; relationship under-named |
| Trapped piece | Bxg2 vs Rh1 | **Hypothesis miss** on both systems historically |
| Forcing checks / mate nets | Re1+, Qxf7+ | Often found; framing of forced replies weak |
| Development vs greed | en passant, Qh4 vs exd5 | Opening principle not applied |
| Practical equal captures | fxe3/Bxe3, Nxa6/Bxa6 | Need structure / future piece placement |
| Material language | “N pawns up”, “two pawns” for piece+pawn | Verification + teaching |
| No engine jargon | Multiple CE | Presentation policy |
| Local lesson not universal maxim | Qxb2 hanging queen | Teaching policy |

These are **conditional** triggers for investigation, not unconditional rules.

---

## E. Missing chess concepts and capabilities

**Not primarily missing as Core primitives:** legality, material counts, pins/hanging facts, Stockfish compare/analyze, review_move licenses.

**Missing or weak:**

1. **Hypothesis generation from board relationships** (Policy/Knowledge).
2. **Teaching templates** when licenses say EFFECTIVELY_EQUAL / BEST / GRADUAL (Policy).
3. **Material/prose integrity** beyond cp equality (Core+Verification) — Phase 6A.
4. **Trapped-piece / mobility** as an explicit analytical question (Skill composition later).
5. **Opening/endgame packs** (product scope; not baseline blockers).
6. **Player-model personalization** of explanation style (later).

Do **not** create one skill per concept; compose primitives under Policy.

---

## F. Teaching and communication patterns

Ideal answers typically:

- Lead with **board relationship**, then SAN.
- Use **short concrete lines** (2–4 ply) that illustrate the idea.
- Contrast the asked alternative with a **local** failure reason.
- Prefer ordinary language: “up a rook”, “both captures are fine”, “slightly more comfortable”.
- Avoid: raw eval (“+1.2”, “0.9 pawns”), unnecessary jargon (“relative pin”) for intermediates, boilerplate takeaways that invent maxims.

Rater-specific preferences (simpler practical move when engine gap tiny; dislike of end-of-answer “lessons”) should stay in **Player Model**, not hard global rules.

---

## G. Root-cause taxonomy

| Code | Category | Confirmed? | Evidence |
|---|---|---|---|
| V-MAT | Verification / material language | **Confirmed (DEV L003)** | Supported claim + false “four pawns up”; official `s3_126d3eb7d3` same family |
| P-TEACH | Pedagogical / teaching policy | Confirmed recurring | Equal-move under-teaching; relationship order; maxim overreach |
| P-HYP | Hypothesis generation | Strongly hypothesized | Trapped rook, pin-first, development over EP |
| P-ROUTE | Skill routing / stop conditions | Hypothesized | Duplicate review_move; skipped review sometimes; over-explore |
| P-EVID | Evidence interpretation | Hypothesized | “Very small difference” when Ideal says meaningful; GRADUAL hedges |
| K-COND | Conditional knowledge | Hypothesized | Opening development, bishop-pair tradeoffs |
| S-END / S-OPEN | Specialized skills | Product gap | K+P ending; opening teaching |
| ESCAPE | Claims not submitted | Confirmed architectural risk | Official: 235/235 supported yet 6 CE — prose can escape verification |

---

## H. Architectural implications

| Layer | Implications |
|---|---|
| **Core** | Piece-language material summaries; `material_piece_delta`; claim provenance; keep search budgets |
| **Skills** | Keep `review_move`; defer new strategic skill until Policy saturates existing facts |
| **Knowledge** | DEV-curated conditional cards only (not FINAL_TEST text) |
| **Policy** | 6B priority: routing, sufficiency, teaching templates, hypothesis triggers |
| **Player Model** | Store stylistic prefs after reliability stable |

---

## I. Feedback-driven improvement recommendations

Pipeline: human feedback → chess validation → root-cause → reusable conditional lesson → architectural destination → controlled change → independent validation → retain/reject.

- Near-term: DEV records L001–L007 only.
- Do **not** weight-update the LLM; do **not** call this RLHF.
- Official feedback: diagnosis only until FINAL_TEST is formally retired as holdout (§M).

---

## J. DEV-eligible candidate learning records

Refine existing proposals (still **NOT DEPLOYED**):

| ID | Destination | Phase |
|---|---|---|
| L001 practical choice when equal | Teaching policy | 6B |
| L002 no raw engine units | Verification/policy presentation | 6A/6B |
| **L003 material claims match pieces** | **Verification** | **6A (implement)** |
| L004 concrete line when BEST large gap | Evidence interpretation | 6B |
| L005 lead with board relationship | Teaching policy | 6B |
| L006 no unverified opponent counters | Candidate policy | 6B |
| L007 no false universal maxims | Teaching policy | 6B |

Source file unchanged except this report’s refinement notes: keep `chess_validation_status` and `PROPOSALS_ONLY_NOT_DEPLOYED`.

---

## K. Official evaluation-only findings

- CE reduced 11→6 but EG gate failed; CIC flat; PV slight / inconclusive.
- Recurring official themes: eval jargon, material metaphor errors, under-explained equal captures, missed relationship-first teaching, one trapped-piece miss family, endgame gap.
- **Do not** ingest Ideal text into Knowledge/Policy/Player Model while FINAL_TEST is the holdout.

---

## L. Revised Phase 6 roadmap

Original 6A–6E sequence remains broadly correct; adjustments from qualitative analysis:

### Phase 6A — Reliability and verification (THIS TASK)
Material piece language, metaphor rejection, claim provenance, bounded integrity. Motivated by **DEV L003** (+ official diagnosis of same family). Low overhead.

### Phase 6B — Reasoning and orchestration policy (NEXT)
Elevate as the main coaching-quality lever: teaching templates (equal / BEST / GRADUAL), relationship-first order, evidence sufficiency, stop conditions, practical comparisons, ban unverified counters. **Do not** wait on new Skills. Highest expected EG/PV/PLA upside after 6A.

### Phase 6C — Knowledge and hypothesis generation
Conditional cards from **DEV-validated** patterns (pin pile-up, trapped piece triggers, development vs greedy captures). Retrieval must stay advisory to Policy.

### Phase 6D — Specialized skills
Only after 6B–6C: threat/mechanism helpers that **compose** Core facts. Avoid skill explosion.

### Phase 6E — Feedback-driven improvement and personalization
Ingest DEV lessons with validation gates; Player Model for style. Optional later: retire current FINAL_TEST to historical, keep frozen baseline metrics, mint new holdout — **not now**.

### Later product packs
Opening, endgame, full-game review, training progression — required by original product goals; **not** gated solely on move-review benchmark deltas.

**Validation:** DEV paired checks + fresh cases; never hill-climb FINAL_TEST.

---

## M. Experimental limitations

1. Single rater; human scores have high variance.
2. Reading official Ideal Reasoning for diagnosis **contaminates** independence for future tuning decisions.
3. Traces ≠ internal reasoning.
4. Ideal answers mix engine-backed lines and teaching taste.
5. Baseline freeze: do not rerun FINAL_TEST for agent tuning.
6. Recommendation: eventually archive FINAL_TEST as historical, preserve official reports/metrics, create a new blind holdout before using this feedback as learning fuel.

---

*End of Stage 1 report. Stage 2 (Phase 6A) proceeds from DEV L003 and Core verification work only.*

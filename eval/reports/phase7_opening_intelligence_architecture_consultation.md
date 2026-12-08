# Phase 7 — Opening Intelligence: Architectural Consultation

**Date:** 2026-12-08  
**Repo HEAD reviewed:** `7ccb571` (`jitarth/phase6d3-strategic-reasoning`)  
**System D feature pin:** `79b5621` (Strategic Reasoning)  
**Constraint:** Consultation only — no production changes, no deferred-eval restart, no Phase 7 implementation.

---

## Executive recommendation (read this first)

**Do not build an opening encyclopedia of thousands of variation essays.**  
**Do build a three-layer stack:**

1. **Identity layer (deterministic, cheap):** position → ECO/name/family/variation via CC0 opening tables + move-order ancestry; optional Lichess Explorer stats as *evidence*, not truth.  
2. **Concept layer (curated, small, reusable):** ~30–80 structure/family/plan cards (Maroczy, IQP, Scheveningen-type, Italian piece placement, …) indexed by **board facts**, not by every ECO leaf.  
3. **Investigation layer (existing skills, gated):** when identity/concept is thin, or the opponent left theory, or the question is tactical/soundness — call ReviewMove / Threat / Tactics / Strategy with **strict budgets**, not the full cumulative multi-skill path.

**Primary explanation engine** for “why / plans / differences” should be:  
**LLM synthesis over (identity + applicable concept cards + current Core facts [+ optional explorer stats])**, with verification of **mechanical** claims only.

**Avoid as primary architecture:** variation-by-variation prose libraries; AGPL-heavy mirrored encyclopedias; engine-first opening recommendations; treating win-rate as suitability; RAG over copyrighted books without clear license.

**What we can guarantee:** reliable naming for common positions; structure-grounded plans that survive many families; fast answers for catalog questions; honest fallbacks off-book.  
**What we cannot guarantee:** grandmaster-quality novelty coverage; perfect move-order nuance for every named line; that every conceptual “why” is objectively unique.

Phased roadmap is at the end (§13–14). Sections below are the critical examination you asked for.

---

## 1. Required capabilities → capability map

| Desired capability | Best primary mechanism | Needs new work? |
|---|---|---|
| What to learn and why | Player Model + family cards + trade-off templates | Yes (recommendation policy + memory fields) |
| Fundamental idea of an opening | Family/structure cards + LLM | Partial (few cards today) |
| Differences between variations | Identity hierarchy + contrast cards / LLM over two packages | Yes (lightweight contrast packs) |
| Why a theoretical move | Identity “main replies” + Core/strategy for *this* position; SF only if soundness asked | Yes (theory neighbor lookup) |
| Pawn structures & implications | Core facts + structure concept cards | Partial (facts exist; named templates mostly missing) |
| Piece placement / coordination | Core + strategy skill + cards | Partial |
| Important squares/files/diagonals | Core relations + cards | Partial |
| Plans both sides | Cards + strategy skill | Partial |
| Pawn breaks / timing | `analyze_strategy` (`investigate_pawn_break`) + cards | Mostly HAVE |
| Tactical themes / defense | Threat + Tactics skills | HAVE |
| Move-order / transpositions | Identity ancestry (play moves backward) | Yes (classifier) |
| Deviations from theory | Detect “left book” → investigate as middlegame | Yes (leave-book detector) + HAVE skills |
| Opening → middlegame transition | Structure cards + strategy | Partial |
| Preference-aligned repertoire | Player Model + recommendation policy | Yes |

**Design principle:** Conceptual understanding comes from **grounded synthesis**, not from memorizing SAN trees. Frequency and eval are supporting evidence, never the explanation itself.

---

## 2. Breadth and scalability — the real problem

### Why both extremes fail

**Manual records for every named variation** (~3.6k Lichess-named lines, many more informal): maintenance explodes; duplication of “Sicilian ideas” across leaves; stale text; still incomplete for deviations.

**LLM-only pretrained knowledge:** fails exactly where users care — misnaming, conflating Najdorf vs Scheveningen, inventing “book” moves, applying Dragons plans to an Open Sicilian that already traded differently.

### Critical assessment of proposed ingredients

| Component | Verdict | Role |
|---|---|---|
| **Position-indexed theory (ECO/name/PGN)** | **Essential, cheap** | Identification + hierarchy + “known continuations,” not explanations |
| **LLM pretrained knowledge** | **Necessary but constrained** | Synthesis/teaching language *only after* identity + facts + cards are in context; forbid ungrounded naming |
| **Deterministic structure recognition** | **High leverage** | Scalable plan retrieval across families; must be *approximate + gated* |
| **Reusable strategic concepts** | **Core of insight** | Same pattern as Phase 6C knowledge, opening-flavored |
| **Opening-family knowledge** | **Worth curating** | Dozens of families, not thousands of leaves |
| **Variation-specific knowledge** | **Sparse, high-value only** | Top tabiyas / sharp systems students actually ask about |
| **Representative master games** | **Optional evidence** | Illustrations, not plan oracles; license/API careful |
| **Annotated opening resources** | **License-limited** | Wikibooks CC-BY-SA usable with attribution/share-alike; commercial books generally **not** |
| **Existing analytical skills** | **Mandatory fallback** | Off-book / tactical / “is this sound?” |
| **Cached analytical evidence** | **Yes, carefully** | Cache identity + explorer stats + *validated* mechanical claims; never cache unverified “why” prose as truth |

**Efficient solution:** Index the world by **position** for names and by **structure/plan features** for explanations. Use variation-specific text only where uniqueness is real (e.g. Poisoned Pawn issues), not to restate “control the center.”

---

## 3. Audit of current architecture (`7ccb571`)

### Already possess (foundations)

**Chess Core** (`services/chess-engine/chess_service/rules/`):

- Structure: isolated/passed/doubled pawns, islands, majorities, outposts, `undeveloped_minors`, open/semi-open files (`structure.py`, claims, `/v1/verify`).
- Relations / mobility / relationship diffs — useful for “what squares matter” and development stories.
- Skills HTTP: `/v1/review-move`, `/analyze-threats`, `/analyze-tactics`, `/analyze-strategy` (including pawn-break investigation).

**Coach knowledge (6C):** `knowledge_record_v1`, retrieval by fact kinds + question tags; **19** cards. Opening-relevant:

- **K012** opening practical (“development vs greed”) — explicitly *not* an encyclopedia.
- **K016–K019** open file / pawn break / piece improvement / isolani — middlegame-shaped but reusable after leaving the opening tree.

**Investigation + verification:** hypothesis state, teaching/license policy, claim verify + revision loop (`investigation.py`, `verify`).

**Coach tools/orchestration:** full tool surface; prompts already carve out “opening definitions” from forced `review_move` paths — good seed for cheap opening routes.

**Player memory (teammate / Siddhanth stack):** SQLite `PlayerMemory` — level, sessions, mistakes; themes include **opening habits** (`knight_on_rim`, `early_queen`, `slow_development`) via `opening_habits()` — geometric, no engine. API: player GET/PATCH/sessions.

**Game review:** `review_game` can surface opening-habit patterns without naming openings.

### Teammate opening-related work

- **Present:** coach LLM service, memory DB, opening-habit detection, CORS/webapp integration notes (`services/coach/README.md`).
- **Not in this tree as product code:** repertoire storage, ECO classifier, opening explorer UI. `apps/web` is README-only here; historical webapp lived on teammate branches.
- **Eval-only Lichess:** puzzle tags / logistic helpers — not opening explorer.

### Must develop for Phase 7

1. Opening **identifier** (EPD → ECO/name/family/variation + ancestry).  
2. **Leave-book / deviation** detector + theory-neighbor moves.  
3. Opening **concept library** (family + structure + sparse variation packs) with applicability gates.  
4. **Question routing** (cheap path vs investigate path) to beat ~39s multi-skill averages.  
5. **Recommendation policy** + Player Model fields (goals, time, style, known lines).  
6. Optional **explorer client** (API or local subset) for frequencies — labeled as statistics.  
7. Optional **claim types** for “named opening id matches position” (mechanical) — *not* for “this plan is correct.”

### Honest gap

We cannot today **verify** “this is the Najdorf English Attack” or “Nd5 is the thematic break in this structure” as rules-backed claims. Plans remain teaching hypotheses unless tied to Core facts or engine soundness questions.

---

## 4. Opening knowledge sources

### A. Identification & hierarchy (explanations: **none**)

| Source | Coverage | License | Form | Cost | Suitability |
|---|---|---|---|---|---|
| **[lichess-org/chess-openings](https://github.com/lichess-org/chess-openings)** | ~3.6k named lines; ECO; PGN; EPD; hierarchical names | **CC0** | TSV / Parquet | Tiny (MBs) | **Best local ID backbone** |
| Polyglot `.bin` books | Continuations/weights | Book-dependent | Binary | Small–medium | Optional “book move?” — not conceptual |
| SCID / other ECO dumps | Similar to above | Varies | Local DB | Small | Redundant if Lichess openings used |

**Classifier algorithm (standard):** walk the game backward (or longest prefix forward) until an EPD hits the table; return deepest name; keep ancestry for family→variation. Handles many transpositions by multiple EPDs per name.

### B. Statistics (explanations: **none**)

| Source | Coverage | License / deps | Storage | Notes |
|---|---|---|---|---|
| **Lichess Opening Explorer API** (`explorer.lichess.org` `/masters`, `/lichess`, `/player`) | Huge practical coverage | API ToS; software AGPL; **do not** redistribute full SST (~TB) lightly | None if API | Win rates, popular replies — **not** plans |
| Local explorer SST | Same | AGPL ops burden | **Terabytes** | Avoid for v1 |
| database.lichess.org PGNs / evals | Games / SF evals | **CC0** dumps | Huge | Offline research only; not needed for coaching v1 |

### C. Explanatory text (actual “why”)

| Source | Coverage | License | Risk |
|---|---|---|---|
| **Wikibooks Chess Opening Theory** | Position-oriented theory pages; uneven depth | **CC BY-SA 4.0** (+ GFDL dual in places) | Usable with attribution + share-alike on adapted text; quality variable; not complete |
| Caissa Codex descriptions | ~141 editorial + generated overviews | Site/code **AGPL-3.0**; names from CC0 | **Do not copy** prose into proprietary store without AGPL compliance |
| Commercial books / Chessable / Chess.com lessons | High quality | Proprietary | **Not** for ingestion |
| Gambiteer-style JSON “why” per move | Small curated sets | GPL-ish projects | Idea pattern OK; don’t vendor without license fit |
| LLM generation offline | Arbitrary | Ours + validation | Useful **draft** only (§10) |

**Critical distinction:** A comprehensive **move** database ≠ comprehensive **explanations**. Plan for explanations to be **sparse and reusable**, identity to be **dense and factual**.

### D. Recommended acquisition policy

1. **Vendor locally:** Lichess `chess-openings` (CC0) as identity DB.  
2. **Optional online:** Explorer API for “what do humans play next?” with clear UX labeling.  
3. **Curate ourselves:** structure/family cards (inspired by chess teaching, not copied).  
4. **Optionally adapt:** Wikibooks snippets behind BY-SA packaging if product license allows.  
5. **Never scrape** paid courses into the knowledge library.

---

## 5. Architecture comparison (A–G)

Scoring is qualitative: **breadth / correctness / insight / OOD generalization / maintenance / hallucination / tokens / LLM calls / engine / latency / complexity**.

### A. LLM-first (+ light ID)

- Breadth: high (names) / insight: uneven  
- Hallucination: **high** without strict grounding  
- Latency: can be **1 LLM call** if ID precomputed  
- **Use:** synthesis layer only, never sole theory source  

### B. Curated opening knowledge library (variation-heavy)

- Insight: high where curated; breadth: **fails** at scale  
- Maintenance: **impractical** for thousands of leaves  
- **Use:** family + sparse tabiya packs only  

### C. Structure-first knowledge

- Breadth across openings: **excellent**  
- Risk: same structure ≠ same plans (piece placement, king safety, phase)  
- Maintenance: moderate (tens of templates)  
- **Use:** primary conceptual index, with **applicability gates**  

### D. Retrieval-augmented (licensed text)

- Insight: can be high; licensing + chunk quality dominate  
- Tokens: can bloat context  
- **Use:** optional Wikibooks-style RAG later; not v1 blocker  

### E. Master-game-based reasoning

- Good for illustrations / “typical middlegame reached”  
- Weak as sole plan source; selection bias  
- **Use:** optional exemplars linked from cards  

### F. Engine-assisted investigation

- Correctness for tactics/soundness: **best**  
- Insight for “ideas of the Italian”: **poor alone**; latency/cost like cumulative D  
- **Use:** gated path only  

### G. Hybrid (recommended)

Combine **C + sparse B + A(synthesis) + F(gated) + identity from §4 + optional E/D**.

| Avoid | Why |
|---|---|
| Variation essay farm | Maintenance / duplication |
| Engine-first repertoire advice | Slow, overfits eval, ignores taste/time |
| Unlabeled stats-as-advice | Popularity ≠ suitability |
| Full local explorer SST | Ops/complexity for v1 |
| Treating LLM memory as book | Silent errors |

---

## 6. Family vs variation knowledge hierarchy

### Representation (recommended): **hybrid index**

```
Position → IdentityNode { eco, name, family, variation_path[], epd, depth }
IdentityNode → ConceptBindings[]  (family-level defaults)
BoardFacts → StructureTemplates[] (IQP, Maroczy, …)  [independent of name]
IdentityNode ∪ StructureTemplates → sparse VariationOverrides (exceptions)
```

**Inheritance rules:**

1. Start from **position facts** (Core).  
2. Attach **structure templates** whose `required_facts` match and `disconfirming_evidence` does not.  
3. Attach **family** concepts from identity (Sicilian: asymmetrical, …) marked `scope: family`.  
4. Apply **variation overrides** only if identity path matches *and* override preconditions hold.  
5. **Overrides win** over family; **disconfirming board facts win** over both.  
6. Never assert family plans if `leave_book` or structure transition invalidated them.

**Example failure mode to prevent:** “Sicilian: always …d6 / …a6 / minority ideas” applied to an already Open Sicilian with trades that removed the typical pawn levers — structure gates must kill the card.

**Duplication control:** write “fight for d4 / c-file pressure” once under Scheveningen-type / Open Sicilian structure cards; Najdorf English Attack override adds “early Be3–Qd2–f3–g4 castling opposite” only.

---

## 7. Structure recognition

### What Core already gives

Exact pawn features (isolated, doubled, islands, open files, …) — **not** named templates (Maroczy, Carlsbad, Hedgehog, Stonewall, KID chains, French closed, Scheveningen skeleton).

### Should we add named recognizers?

**Yes, carefully — a small deterministic library**, not ML.

| Design choice | Recommendation |
|---|---|
| Exact vs approximate | **Feature predicates** (e.g. White pawns c4+e4, no d-pawn; Black d6+e6, …) with confidence `exact \| approximate` |
| Transitions | Emit `structure_before/after` on move; invalidate cards on transition |
| Mirrors / colors | Parameterize by side-to-move / colors |
| Piece-placement deps | Templates list `preferred_pieces` as soft; hard-require only pawns + castling rights when essential |
| Same structure, different plans | Cards carry `exceptions` + require strategy/threat check when kings opposite / material imbalanced |

**Matching ≠ license to dump all associated plans.** Every template needs: `applicable_when`, `not_when`, `typical_plans[]`, `verify_with` (optional skill).

**Priority templates for v1:** IQP, Carlsbad, hanging pawns, Maroczy, Hedgehog-ish, French advance/closed skeletons, KID/Benoni chains, Stonewall, Open Sicilian / Scheveningen-type, Italian/Giuoco quiet center, Queen’s Gambit Exchange fixed center.

---

## 8. Efficient opening recommendation (minimal Stockfish)

### Inputs

- Player Model: level, time available, stated goals (tactics vs positional), color preference, existing repertoire lines (new fields), recurring opening mistakes from memory themes.  
- Family cards: complexity, sharpness, theory_burden (`low|med|high`), skills_trained.  
- Optional: Explorer popularity **as one labeled factor**, never decisive.

### Algorithm (no engine by default)

1. Filter families by level + theory_burden + color.  
2. Rank by fit to goals (e.g. “learn pawn structures” → QGD/Carlsbad; “sharp tactics” → Open Sicilian / King’s Gambit *with warning*).  
3. Produce **2–3 options** with explicit trade-offs (theory load, pawn-structure type, typical middlegames).  
4. Call SF only if user asks “is this line sound at my level against best play?” — shallow compare of 1–2 first moves is enough.

### Integration with teammate Player Model

Extend memory schema (teammate-owned surface) with optional: `repertoire_lines[]`, `avoid_sharpness`, `study_minutes_week`, `openings_tried[]`. Recommendation tool reads these; does not require engine. Opening-habit themes already inform “you struggle with early queen / development — prefer quieter systems first.”

---

## 9. Efficient opening explanations (latency budget)

Cumulative D mean **~38.7s** / C **~24.9s** is unacceptable as the default opening path.

### Question → path matrix

| Question type | Path | Target |
|---|---|---|
| What should I play? | Recommend policy + cards; **0–1 LLM** | ≪10s |
| Idea of this opening? | ID + family/structure cards + **1 LLM** | ≪8s |
| Difference between variations? | Two identity packages + contrast; **1 LLM** | ≪10s |
| Why this theoretical move? | Neighbors + Core facts + **1 LLM**; SF if “forced/only” | ≪12s (SF +5–15s) |
| What structure to aim for? | Structure templates; often **0–1 LLM** | ≪6s |
| Opponent unusual move? | Leave-book → **Threat or ReviewMove or Strategy** (pick one) | 10–25s |
| Is this move tactically sound? | ReviewMove / Tactics | 10–25s |

### Anti-patterns to ban in opening mode

- Sequential strategy + tactics + threats “just in case.”  
- Multiple `analyze_strategy` bursts (seen in cumulative orchestration).  
- `consult_knowledge` spam without fact match.  
- Explorer + full MultiPV + three skills for “what is the Italian?”

**Orchestration rule:** classify intent → attach package → **one** synthesis call → optional **one** skill if `needs_investigation`.

---

## 10. Knowledge generation and validation

| Method | Use |
|---|---|
| Manual expert curation | Family/structure cards; sparse sharp variation packs |
| Licensed extraction (Wikibooks) | Optional secondary corpus with BY-SA handling |
| LLM-assisted drafts | Offline generation of card candidates |
| Offline verification | Mechanical: EPDs, legal lines, Core fact checks on sample FENs |
| On-demand generation | Allowed for answers; **persist only** after validation gates |
| Human feedback | Corrections to cards (DEV-eligible later); never FINAL_TEST leakage |

**Persistable vs not:**

| Claim class | Persist? | How validated |
|---|---|---|
| EPD ↔ name/ECO | Yes | Table lookup |
| Pawn-feature predicates | Yes | Core on fixtures |
| “Nd7–f8–g6 maneuver common in …” | Provisional | Human or multi-source review |
| “Best move is …” | No as eternal truth | Engine ephemeral |
| Strategic narrative prose | Cache as `draft` / `human_approved` only | Never auto-promote LLM prose to `DEV_ALIGNED` |

**Prevent poison cache:** every stored card needs `validation_status`, `provenance`, `version`; retrieval ignores `UNVALIDATED` in production answers (or shows as uncertain).

---

## 11. Generalization beyond known theory

When identity is weak / empty, or `leave_book`, or structure transitioned:

1. **Say so:** “This is off the named lines we know” / “transposed away from the usual structure.”  
2. **Strip** family overrides that failed gates.  
3. **Fall back** to Phase 6 stack: relationships → threats/tactics if forcing → strategy for plans.  
4. **Forbid** inventing opening names or “book moves.”  
5. Optional Explorer: “In similar Lichess positions, humans play X/Y” as statistics.  
6. Prefer **structure cards** that still match over wrong variation names.

This yields useful coaching without fake theory.

---

## 12. Concrete architectural examples

### 12.1 General Italian Game

- **Retrieve:** identity “Italian Game” family; quiet-center / piece-development cards; K012.  
- **Compute:** undeveloped minors, open diagonals to f7/f2 if present.  
- **LLM:** teach ideas (center, Bb5 vs Bc4 trade-offs) from package.  
- **Verify:** only structural/development claims if asserted.  
- **Cost:** ID + 1 LLM; no SF.  
- **Uncertainty:** which Italian branch if few moves played.

### 12.2 Specific Najdorf (e.g. English Attack tabiya)

- **Retrieve:** identity path Sicilian→Najdorf→English Attack; variation override (opposite castling, pawn storm); Open Sicilian structure card.  
- **Compute:** king positions, pawn levers.  
- **LLM:** contrast vs Classical/Scheveningen setups.  
- **SF:** only if asked about a sharp novelty’s soundness.  
- **Cost:** mostly 1 LLM; optional Explorer.  
- **Uncertainty:** exact move-order side lines.

### 12.3 Queen’s Gambit Exchange / Carlsbad

- **Retrieve:** structure template Carlsbad (primary); QGD family secondary.  
- **Compute:** pawn skeleton facts; minority-attack applicability gates.  
- **LLM:** explain plans both sides conditioned on pieces still present.  
- **Cost:** low.  
- **Uncertainty:** whether minority attack is timely (may need light strategy skill).

### 12.4 Sharp theoretical line (Poisoned Pawn–like)

- **Retrieve:** sparse variation pack + tactical theme tags.  
- **Compute:** threat/tactics skill on critical position.  
- **LLM:** explain motifs using skill evidence.  
- **Verify:** tactical claims via engine-backed review.  
- **Cost:** higher (justified).  
- **Uncertainty:** deep theory beyond pack — admit and investigate.

### 12.5 Obscure named opening

- **Retrieve:** CC0 name/ECO if present; else “unnamed / rare.”  
- **Reuse:** any matching structure card.  
- **LLM:** cautious; no fake lore.  
- **Cost:** low–medium.  

### 12.6 Transposition (e.g. English → QGD-like)

- **Retrieve:** deepest EPD name + alternate ancestry; prefer **structure** for plans.  
- **LLM:** explain dual naming and why plans follow structure.  
- **Cost:** low.

### 12.7 Early unfamiliar deviation

- **Detect:** leave-book.  
- **Retrieve:** last known identity as *history*, not authority.  
- **Calculate:** threats + review_move on the deviation.  
- **LLM:** “punish / equalize / ignore” based on skill output.  
- **Cost:** one investigation skill.

### 12.8 Repertoire recommendation

- **Retrieve:** player profile + family meta (sharpness, theory_burden).  
- **No SF.**  
- **LLM:** present trade-offs among 2–3 systems.  
- **Uncertainty:** taste — ask clarifying preference if missing.

---

## 13. Independent recommendation

### Weaknesses in a naïve “hybrid everything” plan

- **Over-integration:** wiring Explorer + RAG + games + all skills + huge card DB recreates the cumulative latency problem.  
- **False precision:** named structures over-applied.  
- **Dual sources of truth:** Explorer win rates vs teaching goals conflict if not labeled.  
- **Variation prose:** still sneaks in as “completeness theater.”

### Unnecessary complexity (defer)

- Local TB explorer replica  
- Full Wikibooks RAG pipeline in v1  
- New multi-agent opening specialist  
- Verifying subjective plans as hard claims  
- Per-ECO LLM-generated permanent essays  

### Missing capabilities that matter

- Opening ID service  
- Intent router / latency budgets  
- Structure template library + gates  
- Leave-book handling  
- Player repertoire fields + recommendation policy  

### Better framing than “Opening Skill = more analyze_*”

Treat Phase 7 as **Opening Context Package + Router**, not a fifth heavy skill that always runs Stockfish. Add a thin `opening_context` tool (deterministic) feeding the LLM; call existing skills only when routed.

### Achievable with current resources

- Broad **naming** coverage (CC0).  
- Insightful coaching on **common structures/families**.  
- Fast answers to syllabus-style questions.  
- Safe off-book fallback using Phase 6D.3 stack.  
- Explainable repertoire suggestions without SF.

### Not realistically guaranteed

- Complete conceptual coverage of all 3.6k names.  
- Novelty-level theory correctness.  
- That every “why” is the unique best pedagogical story.  
- Parity with human opening books.

### Most efficient insightful architecture (summary)

**Identity (CC0) + Structure/Family cards (curated) + LLM synthesis + gated Phase 6 skills + Player Model recommendations + optional Explorer stats.**

---

## 14. Phased implementation roadmap (do not implement yet)

### Phase 7A — Identity & routing (foundation)

- Vend Lichess `chess-openings`; EPD index; ancestry; leave-book flag.  
- Coach tool `opening_context` (deterministic).  
- Intent router: cheap vs investigate.  
- Eval: naming accuracy on held-out PGNs; latency SLOs for “what opening is this?”

### Phase 7B — Concept library v1

- ~40 structure/family cards in knowledge schema (or sibling schema with same retrieval pattern).  
- Applicability gates + exceptions.  
- Wire into cheap path context.  
- Eval: plan relevance ratings on structure positions (blind human or expert spot-check).

### Phase 7C — Recommendation & Player Model hooks

- Repertoire/preference fields (coordinate with teammate).  
- Recommendation policy without SF.  
- Eval: explainability / trade-off presence, not win-rate.

### Phase 7D — Sparse sharp packs + investigation glue

- Handful of high-demand sharp systems.  
- Routed ReviewMove/Threat/Tactics/Strategy with hard caps.  
- Optional Explorer API client (stats labeled).  

### Phase 7E — Optional enrichment

- Wikibooks BY-SA pipeline **if** product licensing OK.  
- Exemplar games.  
- Offline LLM draft → human approve workflow.  

### Explicit non-goals until later

- Replacing Phase 8/9 endgame/integration work.  
- Completing deferred cumulative human eval as a blocker.  
- Claiming opening CE/EG gates without a dedicated opening benchmark.

---

## Decision checklist for the team

Before locking the plan, agree on:

1. **CC0 openings table as mandatory ID backbone?** (Recommended: yes.)  
2. **Explorer API in v1 or later?** (Recommended: later or optional.)  
3. **Card count budget for 7B?** (Recommended: ≤50.)  
4. **Latency SLO for catalog questions?** (Recommended: p50 &lt; 8s wall.)  
5. **Who owns repertoire schema — coach memory vs webapp?** (Coordinate with Siddhanth.)  
6. **License posture on BY-SA Wikibooks adaptation?**  

---

## References (repo)

- Roadmap update: `eval/reports/eval_official_v1_phase6_roadmap.md`  
- Cumulative deferral: `eval/framework/experiments/phase6_cumulative/STATUS.md`  
- Knowledge schema/library: `services/coach/coach/knowledge/`  
- Strategy skill / Core structure: `services/chess-engine/chess_service/skills/`, `rules/structure.py`  
- Player memory: `services/coach/coach/memory.py`

---

*End of consultation. No production code modified for this document beyond adding this report file.*

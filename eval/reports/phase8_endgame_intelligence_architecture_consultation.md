# Phase 8 — Endgame Intelligence: Architectural Consultation

**Date:** 2026-12-08  
**Base:** `jitarth/phase7c-opening-coach-integration` @ `4eeac50`  
**Status:** Consultation only — no production implementation in this document  
**Scope:** Independent architectural recommendation for insightful, computationally efficient endgame coaching

---

## Executive recommendation

Build endgame intelligence as a **thin Phase-7-style context layer** on top of the existing Core, skills, investigation budgets, and verification — not as a second reasoning engine.

**Smallest practical stack:**

1. **Optional local Syzygy 3–5 man** (~1 GB) via `python-chess` for exact WDL/DTZ when installed.
2. **Optional remote Lichess tablebase** for 6–7 man (and DTM ≤6) when online; never mandatory.
3. **Endgame concept library** (conditional knowledge + technique cards) modeled on Phase 7B opening concepts.
4. **Deterministic recognition** of a small set of geometric/material signatures (not outcome claims).
5. **Coach routing Paths A–D** as variations of one shared policy (lookup → conceptual → TB-supported → engine-assisted).
6. **Reuse** ReviewMove, Threat/Tactics/Strategy skills, Stockfish, and `/v1/verify` for investigation and mechanical claims.

Do **not** ship 6-man (~150 GB) or 7-man (~17 TB) local tables by default. Do **not** treat DTZ as mate distance. Do **not** treat material signature recognition as Lucena/Philidor proof.

**Phased roadmap (4 milestones):** 8A Core+TB probe contract → 8B recognition+technique knowledge → 8C coach paths+teaching → 8D complex/middlegame-transition polish.

---

## 1. Objective restatement

The endgame coach must teach **why** and **how**, not only return Stockfish evals, tablebase categories, or long PVs:

- Outcome framing (win/draw/loss) with correct epistemic status
- Technique execution and defensive mechanisms
- Intermediate objectives and activity principles
- Exchange and conversion decisions
- Recognition of theoretical patterns **when justified**
- Useful guidance when patterns and TBs are absent
- Middlegame → endgame transition advice

---

## 2. Audit of existing functionality

### 2.1 Reuse directly

| Capability | Where | Endgame relevance |
| --- | --- | --- |
| Board reconstruction + history | `rules/board.py` | Repetition / 50-move / EP / castling decay |
| Legality, pins | `rules/moves.py` | Technique lines must be legal |
| Terminal + claimable draws | `rules/status.py` | Mate, stalemate, insufficient, 50/75, 3/5-fold |
| Material inventory | `rules/material.py` | TB eligibility, signatures |
| Passed/isolated/doubled/islands/files | `rules/structure.py` | Pawn endings, conversion themes |
| Attacks, pins, hanging | `rules/relations.py` | Rook cuts, king restriction geometry |
| Mobility | `rules/mobility.py` | Activity comparisons |
| Relationship diffs | `rules/relationship_diff.py` | Progress after candidate moves |
| Claim verification | `rules/claims.py`, `/v1/verify` | Mechanical teaching claims |
| Stockfish 17.1 + pool/budgets | `engine/*`, `SyzygyPath` UCI options present | Search when TB absent; optional SF+TB |
| ReviewMove | `skills/review_move.py` | Outcome-preserving vs blunder moves |
| Threat / Tactics / Strategy | `skills/threat_analysis.py`, `tactical_mechanism.py`, `strategic_reasoning.py` | Races, tactics, plans in complex endings |
| Shared skill budgets | `skills/shared_budget.py`, `engine/budgets.py` | Prevent endgame from resetting budgets |
| Investigation + reuse | `coach/investigation.py`, `coach/tools.py` | Hypotheses, caps, evidence reuse |
| Coach verification | `coach/verification.py` | Post-answer claim checking |
| Phase 6C knowledge | `coach/knowledge/*` | General conditional cards |
| Phase 7 opening pattern | `opening_intent.py`, `openings/service.py`, `prompt_context.py`, concept schema | **Best orchestration template** |

### 2.2 Extend (do not replace)

- `strategic_reasoning`: already surfaces passed pawns / improvement ideas; needs endgame hypothesis hooks, not a fork.
- `structure.py`: add a **small** set of endgame recognizers (opposition geometry, square-rule distance, bishop color vs rook-pawn, material signatures) as optional facts — not a parallel rules engine.
- Phase 6C library: only incidental endgame mentions today; add an **endgame pack** with hard applicability gates (Phase 7B style).
- Coach agent: `endgame` is only a deep-routing keyword today; add deterministic endgame intent routing analogous to openings.

### 2.3 New (justified)

- Tablebase probe adapter (local Syzygy ± remote Lichess) with explicit semantics.
- `/v1/endgame-context` (or equivalent) packaging: identity/signature, concepts, TB slice, trajectories, prompt-facing compact block.
- Technique cards with subgoals, progress indicators, disconfirmers.
- Endgame Path A–D routing + budgets.

### 2.4 Explicitly absent today

- No Syzygy/Gaviota/Lichess TB integration in product code (`chess.syzygy` exists in python-chess; architecture tests treat engine TB modules as out-of-band for Core purity checks).
- No Lucena/Philidor/opposition/fortress concept library.
- No endgame endpoint parallel to `/v1/opening-context`.

**Do not duplicate:** separate endgame Stockfish pool, separate verifier, second agent, or a full second strategic skill.

---

## 3. Tablebase architecture

### 3.1 Options compared

| Approach | Coverage | Metrics | Storage | Latency | Offline | Dependency risk |
| --- | --- | --- | --- | --- | --- | --- |
| **Local Syzygy 3–5** via `chess.syzygy` | ≤5 pieces | WDL50, DTZ50'' | **~939 MiB** | µs–ms | Yes | Optional path |
| Local Syzygy 6 | ≤6 | WDL/DTZ | **~149 GiB** | ms | Yes | Too large for default |
| Local Syzygy 7 | ≤7 | WDL/DTZ | **~16.7 TiB** | ms | Yes | Not practical |
| **Lichess** `tablebase.lichess.ovh` | ≤7 std | category, DTZ, precise_dtz, **DTM≤6**, moves | 0 local | network RTT | No | Rate limits; optional |
| Stockfish `SyzygyPath` | whatever local files | used in search | same as local | search-integrated | Yes | Helps engine; poor teaching API alone |
| Gaviota/Nalimov DTM local | typically ≤5/6 | DTM | larger than Syzygy | varies | Yes | Extra format; low ROI if Lichess DTM covers ≤6 |

**Licensing / redistribution:** Syzygy generated table files are freely redistributable; generator is GPL-2. Probe via python-chess is appropriate. Prefer documenting “user-provided path” rather than bundling multi-GB assets in git.

**Lichess API:** no auth; polite `User-Agent` required; rate-limited (one request at a time; 429 → wait ~1 minute). Categories include `win`/`draw`/`loss`, `cursed-win`/`blessed-loss`, `syzygy-win`/`syzygy-loss`, `maybe-*`, `unknown`.

### 3.2 Recommended smallest practical implementation

**Hybrid optional probe, TB never mandatory:**

```
eligibility (piece count, castling, EP handling)
    → try local Syzygy if SYZYGY_PATH configured (prefer 3–5 default)
    → else try Lichess if ENDGAME_TB_REMOTE=1 and online
    → else status=unsupported / unavailable
```

- Default install: **no tables required**; coach still works via knowledge + skills + Stockfish.
- Dev/prod optional: mount **3–5 man Syzygy** (~1 GB) for fast offline exact answers.
- Remote: Lichess for 6–7 man teaching moments and DTM when helpful; cache by normalized FEN; hard timeout; degrade cleanly.
- Optionally set Stockfish `SyzygyPath` to the same directory so search agrees with probes — but **coach teaching must still go through the explicit probe contract**, not opaque SF eval.

**Do not** download 6/7-man collections into the repo or CI by default.

---

## 4. Exact endgame evidence semantics

### 4.1 Representation (proposed wire fields)

| Field | Meaning | Notes |
| --- | --- | --- |
| `eligible` | Piece count ≤ limit and probeable | Castling rights ⇒ Syzygy ineligible |
| `source` | `local_syzygy` / `lichess` / `none` | Always explicit |
| `wdl` | −2..+2 (Syzygy) | −1/+1 = blessed loss / cursed win |
| `category` | Normalized teaching label | Map carefully from Lichess enums |
| `dtz` | Distance to zeroing (plies), possibly rounded | **Not DTM** |
| `precise_dtz` | Unrounded when known | Prefer for near-50-move cases |
| `dtm` | Depth to mate when available | Lichess ≤6; local Syzygy does not provide DTM |
| `halfmove_clock` | From FEN | Affects 50-move interpretation |
| `fifty_move_sensitive` | bool | True if cursed/blessed/syzygy-rounded ambiguity |
| `outcome_claim_license` | `exact` / `exact_with_50_caveat` / `estimate` / `unavailable` | Drives language |
| `best_moves[]` | Moves preserving WDL (and optionally minimizing DTZ) | Label `outcome_preserving`, not “only move” |
| `failure` | `missing_tables` / `ineligible` / `timeout` / `rate_limited` / `corrupt` | Never silent |

### 4.2 Critical distinctions

- **WDL ≠ “easy win.”** Exact win can be long, DTZ-optimal, or practically hard.
- **DTZ ≠ mate distance.** DTZ counts plies to a zeroing move (capture/pawn/mate under Syzygy semantics). Teaching “mate in N” requires DTM or engine mate scores.
- **Cursed win / blessed loss:** theoretical win/loss with perfect play from a fresh 50-move clock may still be drawn under the actual halfmove clock / FIDE 50-move rule. Language must say so.
- **History-dependent draws:** threefold / fivefold / 50-move claims need board history (`PositionRef` stack), not TB alone.
- **Castling / EP:** Syzygy excludes castling rights; EP must be handled per probe rules. Ineligible → fall back to engine/knowledge.
- **Promotion transitions:** probing a position does not automatically prove the post-promotion phase without transitive tables (local 6-man needs 5-man files, etc.).
- **Stockfish eval** is always `estimate` unless a mate score is verified; never merge SF cp into `wdl`.

### 4.3 Integration with ReviewMove and verification

- **ReviewMove:** after a user move, compare pre/post TB WDL (or SF if unsupported). License claims like “throws away the win” only when WDL worsens (or mate/eval gap under existing ReviewMove policy). Prefer TB gap when both positions eligible.
- **Verification:** add claim kinds such as `tablebase_wdl`, `tablebase_category`, `outcome_preserving_move` executed by Core probe — not by the LLM. Strategic technique claims remain **unverified interpretations** unless reduced to mechanical predicates (legal line, material, recognized geometry, TB outcome preserved along a checked line).
- Tablebase evidence **enhances** ReviewMove; it does not replace explanation modes or forcedness licenses.

---

## 5. Theoretical endgame knowledge architecture

Reuse Phase 7B `OpeningConcept`-style records as **`EndgameTechnique` / endgame concepts** with harder predicates.

### 5.1 Technique catalog (priority tiers)

**Tier 1 (MVP teaching value):** elementary mates (K+Q, K+R), opposition & key squares (K+P), square rule, Lucena, Philidor, wrong bishop + rook pawn, basic rook activity / cutting off, simple pawn breakthrough, opposition zugzwang examples.

**Tier 2:** Vancura, triangulation, corresponding squares (limited), connected passers, knight blockades, opposite-colored bishop drawing themes, perpetual/fortress *hypotheses*.

**Tier 3 (hypothesis-only):** complex fortresses, practical conversion heuristics, multi-piece technical wins — always `needs_live_investigation=true`.

### 5.2 Record fields (aligned with existing conditional knowledge)

| Field | Role |
| --- | --- |
| `id`, `title`, `summary` | Stable identity |
| `scope` | `elementary_mate` / `pawn_ending` / `rook_ending` / `minor_piece` / `general_principle` / `transition` |
| `applicability_band` | `current_board` / `future_typical` / `description` |
| `material_signatures` | Soft activation (e.g. `KRPk`) |
| `required_recognizers` | Hard gates (e.g. `philidor_defensive_3rd_rank`) |
| `forbidden_recognizers` | Disqualifiers |
| `preconditions` | Text + machine checks where possible |
| `objectives` / `subgoals` | Ordered intermediate milestones |
| `maneuvers` | Candidate plans (not forced moves) |
| `defensive_resources` | What the defender tries |
| `progress_indicators` | Geometry/activity deltas that count as progress |
| `invalidation` / `disconfirming` | When technique does not apply |
| `exceptions` | Named traps (stalemate, wrong bishop caveats) |
| `illustrative_refs` | Short legal lines / trajectory ids |
| `needs_live_investigation` | Require TB/engine before strong outcome claims |
| `provenance`, `validation_status` | Keep `SOURCE_SUPPORTED_DRAFT` until curated |

**Principle:** matching material (e.g. R+P vs R) does **not** establish Lucena/Philidor. Recognition + preconditions + (optional) TB confirmation license stronger language.

---

## 6. Endgame recognition

### 6.1 Justified deterministic recognizers

| Recognizer | Geometric meaning | Does **not** prove |
| --- | --- | --- |
| Material signature (KBPk, KRPk, …) | Piece counts/types | Outcome or named theme |
| Passed / connected passers | Existing structure facts | Win |
| Square-rule distance | King vs passer race geometry | Tactical interference / checks |
| Opposition geometry (direct/distant) | King opposition pattern | Won K+P ending |
| Key-square occupancy (K+P tables for simple cases) | Candidate key squares | Always win if guarded tactics |
| Bishop color vs promotion square (rook pawn) | Color mismatch flag | Draw without extra conditions |
| Rook on 3rd/6th vs passer | Philidor-like geometry hint | Proven Philidor draw |
| Rook behind passer / cutting file-rank | Activity pattern | Lucena bridge necessity |
| King restricted to edge/corner | Mating net geometry | Mate without technique check |

### 6.2 Avoid over-specialization early

Defer as first-class Core facts: full corresponding-square tables, automatic fortress classifiers, “engine eval flat ⇒ fortress.” Those belong as **hypotheses** investigated by Strategy/Threat + Stockfish (+ TB when eligible).

### 6.3 Semantic rule

Recognition emits `match_kind`: `exact` | `approximate` | `related`, plus `caution`. Teaching prompts must treat approximate matches as **candidates**, same as Phase 7 structure soft-matches.

---

## 7. Technique-based reasoning (central design)

### 7.1 Technique frame (reusable)

For a suspected technique \(T\):

1. **Objective** — e.g. “promote safely,” “hold the draw,” “mate with R+K.”
2. **Subgoals** — ordered milestones (drive king to edge → opposition → escort pawn).
3. **Relevant relationships** — cuts, opposition, bridge square, 3rd-rank rook.
4. **Candidate maneuvers** — short classes of moves, not a single PV.
5. **Defensive resources** — checks from the side, front checks, stalemate tricks.
6. **Progress indicators** — TB WDL preserved + subgoal metric improved; or SF mate bound shrinks; or relationship_diff shows restriction.
7. **Alternatives** — multiple winning approaches when TB lists several WDL-preserving moves.
8. **Invalidators** — wrong bishop conditions fail; pawn can be sacrificed; checks break square rule.

### 7.2 Role of tablebases in technique teaching

TB is a **validator and contrast oracle**, not the teacher:

- Confirm whether the position is theoretically won/drawn (with 50-move caveats).
- Label moves as `outcome_preserving` vs `outcome_worsening`.
- Contrast “DTZ-optimal” vs “technique-aligned” moves: both may be wins; prefer technique-aligned for education when WDL identical.
- Stop lines when a subgoal is achieved (bridge built, Philidor rank secured), not when DTZ hits 0 after a long opaque zeroing path.

**Never** equate shortest DTZ/DTM with easiest teaching line.

### 7.3 LLM role

LLM synthesizes the technique narrative from: recognizers + concept card + compact TB slice + optional 1–2 skill results. It does not invent WDL, legality, or “only move” without evidence.

---

## 8. Representative endgame trajectories

### 8.1 Trajectory types (label explicitly)

| Type | Use |
| --- | --- |
| `illustrative_teaching` | Short legal line showing a maneuver; not claimed unique |
| `outcome_preserving` | TB/engine says WDL preserved |
| `engine_supported` | SF eval/mate supports assessment |
| `forced_sequence` | Only after ReviewMove/tactics forcedness licenses |
| `sampled_defense` | One legal defensive try among many |

### 8.2 Selection policy

- Prefer **≤6–10 plies** instructive snippets ending at a milestone.
- Cap branching: one main teaching line + at most one defensive resource illustration.
- If multiple TB wins exist, show **technique-ranked** win, mention peers as also winning — do not invent superiority.
- Where defenses vary, say “for example,” never “forced.”

Store trajectories like Phase 7B: validated legal replay, provenance, not frequency claims.

---

## 9. Generalization to complex endgames

When TB unavailable and no Tier-1 pattern matches:

```
material/structure facts
  → retrieve general endgame principles (activity, passed pawns, exchanges)
  → propose 1–3 hypotheses (Strategy skill / knowledge)
  → investigate with Threat/Tactics/ReviewMove under shared budgets
  → one LLM synthesis with uncertainty
```

Theoretical cards propose hypotheses; **existing skills** test applicability. No separate endgame search engine.

Middlegame → endgame questions: reuse Strategy + ReviewMove compare of “trade into X” candidates; endgame concepts apply as `future_typical` with explicit “after liquidation” band.

---

## 10. Efficient execution architecture

Mirror Phase 7; keep **one coach loop**, deterministic router (no router LLM).

| Path | When | Behavior | Compute |
| --- | --- | --- | --- |
| **A Direct factual** | “Is this mate?” / insufficient material / trivial identity | Status + material; optional TB WDL one-liner | 0 LLM or 0 if fully deterministic |
| **B Conceptual technique** | Named theme / how to play principle | Prefetch endgame-context; **no** engine skills by default | 1 LLM |
| **C TB-supported investigation** | Eligible ≤N pieces + outcome/technique ask | Probe TB; optional move contrasts; still technique narrative | 1 LLM + TB (± tiny move probes) |
| **D Engine-assisted** | Ineligible/complex / transition / fortress hypothesis | Cap skill calls (suggest ≤2) + SF; reuse evidence | 1 LLM + bounded skills |

Paths are **shared-policy variations** (tool masks + budgets), not new agents.

**Progressive disclosure:** Path A identity/status; Path B concepts+recognizers; Path C adds TB slice; Path D adds skill digests — avoid dumping MultiPV PVs into the prompt.

**Budgets (proposal):** `endgame_max_tb_probes` (e.g. 8), `endgame_max_skill_calls` (e.g. 2), tool rounds reduced for B/C; shared node budgets unchanged inside skills.

---

## 11. Verification and teaching language

| Claim class | Verifier | Speak as |
| --- | --- | --- |
| Material, passed pawn, legal move, mate/stalemate now | Rules `/v1/verify` | Fact |
| Opposition geometry / square rule numbers | New recognizer claims | Geometric fact + caution |
| TB WDL/category / outcome-preserving move | TB probe claims | Exact with caveats |
| “This is Lucena” | Recognizer preconditions (± TB) | Pattern match, provisional unless hard gates pass |
| “Bridge wins” technique narrative | Partial: line legal + WDL preserved | Interpretation |
| Fortress / practical draw | Engine + negative search for breakthrough | Hypothesis / estimate |
| Best practical chance | Never fully verified | Soft guidance |

**Uncertainty grammar:** exact / exact-with-50-move-caveat / pattern-suggested / engine-estimate / unknown.

LLM controls investigation choices; **chess truth** stays in Core, TB, and skills.

---

## 12. Worked architectural examples

Legal representative positions; computational expectations are order-of-magnitude.

### 12.1 Elementary K+R mate

- **FEN:** `8/8/8/8/8/4k3/8/4K2R w - - 0 1` (illustrative KR vs K).
- **Recognizes:** material `KRK`; king not yet edged.
- **Retrieves:** elementary rook-mate technique (box / edge / opposition waiting).
- **Calculates:** optional TB WDL=+2; short teaching line to restrict king.
- **TB:** exact win; DTZ/DTM if available — use for validation, not as the explanation.
- **LLM:** explains restriction → waiting → mate pattern.
- **Verified:** material, legality, optional TB; not “only winning plan.”
- **Compute:** Path B/C; TB probe µs–ms or skip; 1 LLM; 0 SF typical.
- **Uncertainty:** low on outcome if TB; technique has alternatives.

### 12.2 King-and-pawn opposition

- **FEN (repo eval):** `8/8/8/4k3/8/4K3/4P3/8 w - - 0 1`.
- **Recognizes:** K+P vs K; opposition/key-square geometry candidates.
- **Retrieves:** opposition / key squares card.
- **Calculates:** TB (3-man) WDL; compare `Ke4` vs alternatives for WDL/DTZ.
- **TB:** establishes theoretical result; does not name “opposition” by itself.
- **LLM:** ties move choice to opposition/key squares.
- **Verified:** WDL, legal moves; opposition as geometry if recognizer fires.
- **Compute:** Path C; tiny; 1 LLM.
- **Uncertainty:** low if TB present.

### 12.3 Pawn race with tactics

- **Example theme:** both sides passers; checks/interference possible (construct concrete legal race in implementation tests).
- **Recognizes:** passers + square-rule hints (soft).
- **Retrieves:** pawn-race principle with `needs_live_investigation`.
- **Calculates:** Threat/Tactics and/or SF; TB only if ≤5–7 and eligible.
- **TB:** may be unavailable (many pieces) or decisive if simplified.
- **LLM:** explains race **and** why tactics break naive square rule.
- **Verified:** passer facts; concrete tactics via skills; not square-rule win alone.
- **Compute:** Path D; ≤2 skills; careful budgets.
- **Uncertainty:** medium–high without TB.

### 12.4 Lucena

- **Theme:** R+P vs R, attacking king in front of pawn, bridge needed (standard Lucena setups).
- **Recognizes:** `KRPk` signature + Lucena-like geometry **approximate** until hard preconditions pass.
- **Retrieves:** Lucena technique (build bridge, check shelter).
- **Calculates:** TB if 5-man present — confirms win; lists preserving moves.
- **TB:** win ≠ “you must follow DTZ line.”
- **LLM:** teaches bridge subgoals; may prefer instructional bridge over opaque DTZ zeroing.
- **Verified:** TB WDL; legal bridge snippet; Lucena **name** only if gates pass.
- **Compute:** Path C; 1 LLM; 0–1 ReviewMove if user suggests a move.
- **Uncertainty:** naming vs winning — separate.

### 12.5 Philidor

- **Theme:** defensive R on 3rd rank vs R+P.
- **Recognizes:** Philidor-like geometry (approximate).
- **Retrieves:** Philidor hold + when it breaks (pawn to 6th).
- **Calculates:** TB draw confirmation when eligible; contrast moves that abandon 3rd rank.
- **TB:** draw license with 50-move awareness.
- **LLM:** defensive mechanism narrative.
- **Verified:** TB draw; rank geometry; not “always hold” if preconditions fail.
- **Compute:** Path B/C; low.
- **Uncertainty:** medium if only approximate match.

### 12.6 Wrong-colored bishop + rook pawn

- **Theme:** bishop cannot control promotion square of RP; defending king can reach corner.
- **Recognizes:** bishop color vs promotion square; rook pawn; corner reachability **geometry**.
- **Retrieves:** wrong-bishop drawing card with explicit extra conditions.
- **Calculates:** TB if few pieces; else Strategy + care.
- **TB:** often exact draw when eligible.
- **LLM:** explains conditions; warns when king is cut off from corner.
- **Verified:** color mismatch fact; TB if any; **not** draw from color alone.
- **Compute:** Path B/C.
- **Uncertainty:** high if king cannot reach corner — must investigate.

### 12.7 Complex rook ending outside TB

- **Theme:** 8+ pieces or no tables; practical R ending.
- **Recognizes:** material, passers, rook activity facts only.
- **Retrieves:** general rook-ending principles (activity, behind passers, checks).
- **Calculates:** Strategy ± Threat; SF estimates; **no fake TB**.
- **TB:** `unavailable`.
- **LLM:** practical plans + uncertainty; avoid “theoretical draw/win” wording.
- **Verified:** structure/activity facts; engine claims only if checked.
- **Compute:** Path D; bounded.
- **Uncertainty:** high — state it.

### 12.8 Several equally winning moves

- **Recognizes:** eligible TB win.
- **Retrieves:** technique card if any.
- **Calculates:** TB move list filtered to WDL-preserving; cluster by idea.
- **TB:** multiple wins; DTZ ranks ≠ pedagogy ranks.
- **LLM:** “Several moves keep the win; one clear plan is …”
- **Verified:** each cited move outcome-preserving.
- **Compute:** Path C; probes ≤ few.
- **Uncertainty:** which is “easiest” for humans — subjective, unlabeled as fact.

### 12.9 Generic principle fails

- **Example:** “rooks belong behind passed pawns” but here a side check forces a draw / “activity” move blunders mate.
- **Recognizes:** principle tag soft-hit.
- **Retrieves:** principle with `needs_live_investigation` + exceptions.
- **Calculates:** ReviewMove/Tactics on the principle move vs alternatives; TB if eligible.
- **TB/SF:** show principle move worsens WDL or eval.
- **LLM:** teach the exception; do not discard the principle globally.
- **Verified:** move comparison; exception instance.
- **Compute:** Path D light.
- **Uncertainty:** scope of exception.

### 12.10 Middlegame transition into endgame

- **Theme:** choose whether to liquidate into K+P or R ending.
- **Recognizes:** not yet an ending; `future_typical` endgame concepts.
- **Retrieves:** transition guidance + target ending cards.
- **Calculates:** compare candidate liquidations via ReviewMove/Strategy/SF; optional TB **only after** forced simplification to eligible material (speculate carefully).
- **TB:** usually N/A on current board.
- **LLM:** trade-offs of resulting endings; avoid claiming TB outcomes for positions not reached.
- **Verified:** legal trades; eval gaps if claimed; resulting material signatures.
- **Compute:** Path D; 1–2 skills.
- **Uncertainty:** high on long conversion; say so.

---

## 13. Independent critical assessment

### What is most useful

1. Technique cards with hard gates + subgoals  
2. Optional exact TB with honest semantics  
3. Path routing that keeps ordinary teaching cheap  
4. Reuse of ReviewMove/Strategy/Threat for complex cases  

### Reuse vs new

- **Reuse:** Core facts, skills, budgets, verify, Phase 7 packaging pattern.  
- **New Core primitives:** only small recognizers (opposition geometry, square rule, bishop-color/RP, material signatures).  
- **Avoid:** new agent, mandatory cloud TB, 6/7-man local default, fortress neural nets, DTZ-as-mate UX.

### Where tablebases help / fail

- **Help:** exact outcomes, outcome-preserving move sets, validating technique lines, ReviewMove “threw away the win.”  
- **Fail:** naming techniques, choosing educational lines, complex >7 pieces, history-dependent draws, practical human difficulty, fortress judgment without search.

### Resource-realistic plan

With current stack and no multi-hundred-GB downloads: **8A–8C deliver a strong coach** for elementary through 5-man technical endings; remote TB extends to 6–7 when online; complex endings lean on Phase 6D skills.

### Feasibility experiments (optional, small)

- Probe latency with local 3–4 man sample tables.  
- One Lucena + one Philidor recognizer gate precision test on a dozen FENs.  
- Confirm Lichess category mapping against `chess.syzygy` on overlapping 5-man positions.  
No broad benchmark required before Phase 8 implementation.

---

## 14. Phased implementation roadmap

### Milestone 8A — Endgame evidence substrate

- TB adapter: local Syzygy optional + Lichess optional; eligibility; WDL/DTZ/DTM fields; failure modes.  
- Contract: probe response schema + verify claim kinds.  
- No coach teaching product yet beyond API smoke.  
**Exit:** deterministic tests with/without tables; degraded mode works.

### Milestone 8B — Recognition + technique knowledge

- Material signatures + small recognizer set.  
- Endgame concept/technique library (Tier 1) with hard gates, subgoals, trajectories.  
- `/v1/endgame-context` packaging + progressive disclosure (engine-side), Stockfish still unused for pure B.  
**Exit:** Lucena/Philidor/opposition/wrong-bishop packages retrieve correctly; false positives gated.

### Milestone 8C — Coach integration (Paths A–D)

- Deterministic `route_endgame_intent`.  
- Prefetch endgame-context; tool masks; budgets; technique-first prompts.  
- TB-aware ReviewMove contrast when eligible.  
- Diagnostics + short smoke (credentials permitting for LLM).  
**Exit:** teaching answers for Tier 1 themes; complex asks fall through to Path D without inventing TB.

### Milestone 8D — Complex endings + transitions

- Richer Path D policy; fortress/hypothesis playbooks; middlegame liquidation compare.  
- Cache/remote TB polish; optional SF `SyzygyPath` alignment.  
- Curate validation_status promotions carefully.  
**Exit:** useful guidance outside TB; transition questions grounded; still no mandatory TB dependency.

**Out of scope for early Phase 8:** Phase 7D personalization coupling, cumulative human eval restart, Phase 6E feedback loops, model changes.

---

## 15. Non-goals (reconfirmed)

- No production code changes in this consultation.  
- No deferred eval restart.  
- No live LLM endgame checks without credentials.  
- No LLM swap.  
- No premature Phase 8 implementation.  
- No edits to teammate player-model work.

---

## 16. Final recommendation (for immediate implementation kickoff)

Adopt the **Phase-7-shaped endgame context layer** with **optional hybrid tablebases (local 3–5 + remote Lichess)** and a **Tiered technique library**. Teach with subgoals and outcome-preserving contrasts; keep Stockfish/skills as selective investigators; keep verification mechanical; keep TB optional.

Start at **Milestone 8A** next.

---

## Appendix A — Key references in-repo

- Rules: `services/chess-engine/chess_service/rules/{board,status,material,structure,relations,mobility,claims}.py`  
- Skills: `services/chess-engine/chess_service/skills/{review_move,threat_analysis,tactical_mechanism,strategic_reasoning}.py`  
- Opening template: `services/coach/coach/opening_intent.py`, `services/chess-engine/chess_service/openings/*`  
- Knowledge schemas: `openings/knowledge/schema.py`, `coach/knowledge/*`  
- Eval signal: `s4_ft_endgame-king-opposition` (`8/8/8/4k3/8/4K3/4P3/8 w - - 0 1`)

## Appendix B — External TB facts (consultation-time)

- Syzygy 3–5 ≈ 939 MiB; 6 ≈ 149 GiB; 7 ≈ 16.7 TiB (sesse / CPW figures).  
- `python-chess` Syzygy: WDL50 + DTZ50'' with rounding; no castling; DTZ ≠ DTM.  
- Bundled Stockfish exposes `SyzygyPath`, `SyzygyProbeLimit`, `Syzygy50MoveRule`.  
- Lichess tablebase: ≤7 standard; DTM ≤6; cursed/blessed/syzygy-rounded categories; rate-limited public API.

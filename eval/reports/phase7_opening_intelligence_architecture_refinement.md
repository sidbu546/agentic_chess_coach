# Phase 7 — Architecture Consultation Round 2: Scalable Variation Understanding

**Date:** 2026-12-08  
**Prior report:** `eval/reports/phase7_opening_intelligence_architecture_consultation.md`  
**Repo HEAD:** `7ccb571` (no production changes for this note)  
**Feasibility:** offline Core fingerprint experiment only (local Python; not committed as product code)

---

## Agreement and the remaining gap

Round 1’s stack remains correct as the **default product architecture**:

CC0 identity · family/structure cards · LLM synthesis · gates · selective Phase 6 skills · player-aware recommendations · optional Explorer stats · no encyclopedia · no mandatory engine-heavy opening path.

The gap you flagged is real: **naming a variation ≠ explaining why that variation exists**, especially when no variation card is curated.

This round evaluates **Derived Variation Evidence (DVE)**, **contrastive reasoning**, **fingerprints**, and **representative trajectories** as ways to close that gap without thousands of essays—and challenges where those mechanisms are insufficient.

---

## 1. Separate opening identity from theory coverage

### Problem with binary “leave-book”

`lichess-org/chess-openings` (~**3,865** named lines across ECO volumes `a.tsv`–`e.tsv`) is a **catalog of named positions + defining PGNs**, not a theory oracle. Missing from the catalog means “not in this name table,” not “outside human opening theory.”

### Recommended catalog-state model

Attach a structured **`OpeningCatalogState`** to every coaching context (deterministic):

| Field | Meaning |
|---|---|
| `exact_match` | Current EPD equals a catalog entry |
| `matched_entry` | `{eco, name, epd, defining_pgn, depth}` if exact |
| `last_historical_match` | Deepest catalog hit on a prefix of the move path (or walking backward from current) |
| `match_ancestry` | Chain of catalog hits along the path (family → variation → subvariation) |
| `in_catalog_continuation` | Side to move has ≥1 legal move that reaches another catalog EPD from here (local child edge) |
| `catalog_children` | Those child moves + destination entry ids (compact) |
| `outside_catalog_coverage` | No exact match **and** no catalog child from `last_historical_match` along the played move |
| `reentered_catalog` | Current is exact match after a ply that was `outside_catalog_coverage` |
| `historical_continuation_available` | Explorer/book/master sample suggests common human moves (optional; **separate channel**) |
| `theory_status` | Enum below — **never** equated with catalog membership alone |

**`theory_status` (epistemic, not catalog):**

- `catalog_named` — exact catalog match  
- `catalog_lineage` — on a path with historical matches; may be between named nodes  
- `statistically_common` — no/weak catalog hit but Explorer/book frequency evidence (optional)  
- `unknown` — no catalog lineage and no statistical evidence retrieved  
- `contradictory` — catalog vs stats disagree (rare; surface uncertainty)

### Transpositions and leave/re-enter

- **Classify by EPD**, not only by the defining PGN that created the name (table already duplicates EPDs for common transpositions).  
- Maintain both **path lineage** (what was played) and **position identity** (what it is now).  
- If the path goes outside catalog children then later hits an EPD again → `reentered_catalog=true`; explanations should prefer **current** identity + structure, and treat earlier names as history.  
- Do **not** call this “back in book” in the engine-book sense; call it “rejoined a named catalog position.”

### Representation sketch

```text
OpeningContext {
  path: [San...]
  position_epd: Epd
  catalog: OpeningCatalogState
  structure_facts: CoreSnapshot
  dve: DerivedVariationEvidence | null   // §2
  applicable_cards: [CardId...]          // gated
  optional_stats: ExplorerSlice | null
}
```

---

## 2. Derived Variation Evidence (DVE)

### Proposal (refined)

For a named entry (and for contrast pairs), compute a **compact factual package**:

1. **Defining line** from catalog PGN (or path to last match).  
2. **Distinguishing move(s)** vs a chosen related node (sibling under common ancestor, or parent).  
3. **Mechanical consequences** of those moves via Core:  
   structure snapshot; undeveloped minors; open/semi-open files; castling rights; mobility summaries; relationship_diff vs parent (hanging/pins/opened attacks/material delta).  
4. **Card bindings:** which family/structure cards still pass gates on the *child* position.  
5. **Provenance:** catalog id, parent id, Core version, timestamp.

### What Core already supports (audit)

| Need | Support | Notes |
|---|---|---|
| Structure facts | **Yes** — `structure_snapshot` | Isolated/doubled/passed/islands/majority/outposts/files/undeveloped |
| Relationship changes after a move | **Yes** — `relationship_diff(before, after)` | Explicit caution: factual, **not** causal/strategic purpose |
| Mobility | **Yes** — `piece_mobility` / focus mobility in snapshots | Default snapshot mobility is **focus-limited** (hanging/pins), not full-board unless we expand focus |
| Piece placement delta | **Yes** — trivial `piece_map` diff (not a named Core API; cheap) | |
| Square control (full) | **Partial** — `attacked_squares` exists; full heatmaps not packaged | Enough for local diffs; avoid huge blobs |
| Pawn breaks “available” | **Partial** — candidate via strategy skill / heuristics; **not** a pure Core predicate today | List legal pawn advances that change structure as a cheap heuristic; do not call them “thematic” without cards/LLM |
| Castling / king placement | **Yes** — board castling + king squares | |
| Tactical relationships | **Partial** — pins/hanging/check in snapshots; deep tactics need skills | |

**Substantial Core changes are not required** for a v1 DVE builder. Optional polish: a `peer_snapshot_delta(a, b)` helper (two absolute snapshots) and richer default mobility focus for opening fingerprints—convenience, not new chess truth.

### Observable vs interpretive (hard line)

| Observable (DVE may assert) | Interpretive (must not treat as proven by DVE) |
|---|---|
| After `…a6`, Black’s pawn is on a6; b8-knight still undeveloped vs Classical’s knight on c6 | “a6 is played to prepare …b5 and stop Bb5” |
| Files c/d semi-open in Open Sicilians | “Black’s plan is a minority attack / kingside storm” |
| `relationship_diff` new pin / hanging | “This variation exists to create that pin” |
| Undeveloped bishop list shrunk | “Therefore development is the idea of the line” |

**DVE is an evidence substrate for LLM synthesis and card gating — not an automatic “distinctive idea” extractor.**

### Feasibility experiment (local, non-production)

On 12 representative positions using existing Core:

- **~0.8 ms / position** fingerprint (structure + mobility summary + castling + piece map).  
- Extrapolated **~3 s** wall time for ~3.7k catalog positions; **~8 MB** JSON if compact fingerprints stored for all.  
- Parent→child diffs at Open Sicilian branch (`…a6` / `…Nc6` / `…e6` / `…g6`): often **tiny** structural file deltas; clearest mechanical signal is **piece-map / development** (e.g. Classical develops Nb8; Najdorf does not yet).  
- Peer Najdorf vs Classical: same open c/d files; difference is **a6+Nb8 vs a7+Nc6**, not a new pawn skeleton.

**Implication:** DVE is cheap and worth having, but **at the naming node alone it frequently underdetermines the pedagogical “why.”** Trajectories and/or curated/LLM conceptual framing remain necessary for many famous variations (§5, §7).

---

## 3. Contrastive opening reasoning

### Method (no per-pair engine jobs)

1. Resolve both variations to catalog entries (or last historical matches).  
2. Find a **meaningful common ancestor** in the **catalog DAG/tree**: deepest shared prefix position that is itself catalog-named (or the deepest shared path node).  
3. Emit DVE for A vs ancestor, B vs ancestor, and a **peer delta** of absolute snapshots at A and B.  
4. Bind cards that apply to both vs only one (gate diffs are highly explanatory).  
5. One LLM synthesis: gains / concessions / commitments / typical middlegames — constrained to evidence packages.  
6. Skills/engine only if the contrast hinges on tactical soundness or the user asks “which is stronger.”

### Caveats you correctly flagged

- Multiple branch points (Accelerated Dragon vs Dragon diverge earlier than “one move”). Prefer **LCA depth** disclosure: “these lines already differed at move 4.”  
- Transpositions: same EPD, different paths — contrast **identity+structure**, mention path only as history.  
- Reasons not in mechanics: psychological/repertoire/theory-load — say so; don’t invent board causes.

### Efficiency

Contrast packages are deterministic set ops + 2–3 fingerprints. **No** separate SF investigation by default.

---

## 4. Mechanical fingerprints at scale

### Suggested contents (compact)

- `epd`, `eco`, `name`, `parent_epd` / related ids  
- Defining last move(s)  
- Structure snapshot (Core)  
- Undeveloped minors, castling, turn  
- Compact mobility totals (optional; skip full per-piece dumps)  
- Optional: diff vs parent only (store child-centric delta to shrink)  
- `applicable_card_ids` (computed at serve time or cached with card version)  
- `core_version`, `catalog_version`, `fingerprint_version`

Avoid storing full `relationship_diff.before/after` blobs for all nodes (duplicates parent).

### A vs B vs C

| Approach | Cost | Storage | Latency | Maintenance | Verdict |
|---|---|---|---|---|---|
| **A. Full offline precompute** | ~seconds of CPU periodically | ~5–15 MB | µs–ms lookup | Rebuild on catalog/Core bump | **Justified if** you want stable artifacts/tests; cheap enough |
| **B. On-demand only** | ~1 ms/pos/request | 0 | fine for one; adds up in multi-contrast | None | Good default |
| **C. Lazy + persistent cache** | first hit ~1 ms; then free | grows to A | best UX | invalidate by versions | **Recommended default** |

**Not justified:** offline Stockfish MultiPV for all EPDs; offline LLM essays for all names.

**Precomputation is optional**, not architectural destiny—the experiment shows A is *affordable*, not that it is *required* on day one. Prefer **C**, with optional batch warmup for popular EPDs.

---

## 5. Representative opening trajectories

### Why needed

Distinctive ideas often appear **after** the naming move (English Attack storms, minority attack execution, Dragon Yugoslav contact). DVE at the catalog leaf is frequently a **commitment seed**, not the full story.

### Lightweight trajectory sources

| Source | Role | Caution |
|---|---|---|
| Descendant paths in local catalog | Free, licensed CC0 | Sparse; only named descendants |
| Polyglot / public books | Continuations | Weights ≠ plans; license per book |
| Lichess Explorer (optional) | Popular replies | Stats bias by rating/time; API dependency |
| Representative master games | Illustrations | Cherry-picking risk |

### Policy

- Prefer **2 short trajectories** (≈4–8 plies), labeled `illustrative`, never `forced` / `best`.  
- For each endpoint: structure fingerprint + card gates (tiny).  
- Diversify: if Explorer used, take top-2 replies with frequency caps; avoid only the single hottest line.  
- Cap context: store trajectory as move list + endpoint fingerprint ids — **not** full PGN commentary.  
- **Storage:** lazy generate + cache popular (name → trajectories); dynamic Explorer fetch only when cache cold and policy allows.

**Are trajectories necessary?** For **many** high-value explanations, **yes (lightweight)**. For early naming (“what is this called / basic family idea”), **no**.

---

## 6. Knowledge hierarchy and coverage

Your five sources are sound **if roles stay strict**:

| # | Source | Role |
|---|---|---|
| 1 | General chess Knowledge (6C) | Universal tactics/strategy priors |
| 2 | Opening-family Knowledge | Shared aims/trade-offs |
| 3 | Pawn-structure Knowledge | Cross-family plans with gates |
| 4 | Sparse variation-specific Knowledge | Only where uniqueness is high |
| 5 | Derived Variation Evidence | Board-true commitments + diffs |

### Interaction / invalidation

```text
applicable = cards whose required_facts ⊆ board ∧ not disconfirmed
override = variation cards matching identity path
final_cards = override ∪ (applicable \ overridden)
narrative_evidence = DVE + optional trajectories + optional stats
LLM synthesizes only from final_cards ∪ narrative_evidence ∪ identity
```

- Board/DVE **invalidates** cards (e.g. Carlsbad minority attack card dies if structure dissolved).  
- Missing curated card → still explain via **family + structure + DVE (+ trajectory)**.  
- Missing all of that → **honest uncertainty** + Phase 6 investigation; **no fabricated “theory says.”**

### Complexity check

This is **not** too many layers if (4) stays sparse and (5) is a computed artifact, not a second prose library. Complexity risk is operational (caching/versions), not conceptual.

---

## 7. Distinctive ideas vs generic advice

### How to push past “develop, center, castle”

Pipeline for “why does this variation exist?”:

1. Identity + LCA contrast to nearest sibling (§3).  
2. DVE peer/parent deltas — name **concrete commitments** (…a6 vs …Nc6; …g6 vs …e6).  
3. Card gate diffs — “Dragon-type kingside fianchetto plans apply here; Classical does not.”  
4. Optional short trajectory endpoints — “often reaches positions with opposite-side castling / fixed center / …”  
5. LLM must lead with **trade-off sentence** grounded in 2–4; generic principles only as backdrop.

### How much is truly derivable today?

| Element | Derivable from Core/DVE? | Needs cards / trajectories / LLM priors? |
|---|---|---|
| What changed on the board | **Yes** | |
| What options retained/relinquished (castling, pawn levers present) | **Mostly** | |
| Central strategic purpose | **Weakly** | **Usually yes** |
| Distinctive trade-off vs sibling | **Partial** (from contrast) | LLM + cards sharpen |
| Why piece placements matter | **Partial** | Cards / trajectories |
| Typical plans both sides | **Weak at leaf** | Cards + trajectories |
| Structural targets | **If structure differs** | Else interpretive |
| Differentiation from nearby lines | **Good with LCA+DVE** | |

### Explicit limitations

- Mechanics ≠ motivation (Bb5-prevention is interpretive).  
- Catalog siblings may be pedagogically wrong contrast partners.  
- LLM priors still fill gaps — must be framed as teaching hypothesis when unsupported.  
- Sharp theoretical raison d’être (compensation for a pawn) often needs **tactical skill**, not DVE.

---

## 8. Computational policy

Agreed flow:

**Intent detect (deterministic/rules) → build OpeningContext → sufficiency → optional investigate → one synthesis LLM → mechanical verify/revise if claims present.**

### One-LLM-call path for ordinary explanations?

**Yes, for catalog Q&A** (“what is this / idea / difference / structure aim”), if:

- Intent ≠ soundness/tactics/deviation punishment  
- Context built without tool-loop LLM  
- Synthesis is the **only** LLM  
- Verification runs **only if** the model emits verify-bound claims; many opening answers can be prompted to stick to already-checked facts and avoid claim spam  

**Account for revision:** worst case synthesis + verify + one revision ≈ **2–3 LLM calls**. Opening mode should **prefer claim-light answers** citing packaged facts to keep p50 near **1 call**.

### Budgets (not rigid one-skill)

Shared per-request budget example: `max_skill_calls=2`, `max_sf_nodes=…`, `max_explorer_calls=1`, stop on sufficiency. Allow 0–2 skills when needed; forbid “run all skills.”

Existing coach loop can support this **with routing/policy changes** (Phase 7 implementation later)—not by hoping the generic midgame loop stays thin.

---

## 9. Broader explanatory coverage strategy

| Mechanism | Initial role |
|---|---|
| Family + structure cards | **Primary curated insight** — size by coverage needs, not a hard “≤50” dogma; expect growth then plateau |
| DVE + fingerprints | **Primary scalable differentiator** for unnamed-card variations |
| Representative trajectories | **Selective** for popular families / sharp systems |
| Sparse variation cards | Only high confusion / high traffic / high error risk |
| LLM offline drafting | Draft cards → human approve; never auto-trust |
| On-demand explanations | Default UX; persist only approved artifacts |
| Licensed retrieval (Wikibooks) | Defer until license packaging decided |

**Initial coverage strategy:** catalog ID + DVE/contrast + ~family/structure card set driven by student questions and eval failures + lazy trajectories for top N families. **Do not** auto-promote LLM prose to trusted knowledge.

---

## 10. Concrete examples (refined architecture)

### 10.1 Major family — Open Sicilian (after 1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3)

- **Retrieve:** catalog match / lineage; Open Sicilian family card; structure facts (semi-open c/d).  
- **DVE:** vs Closed Sicilian / vs 2…Nc6 branches as available.  
- **LLM:** 1 call — asymmetrical center trade explanation.  
- **Engine:** 0.  

### 10.2 Popular variation — Najdorf (`…a6`)

- **Retrieve:** exact name; parent Open Sicilian; sibling Classical.  
- **Compute:** DVE parent/peer (a6 vs Nc6 piece-map; undev minors).  
- **Cards:** family + any Najdorf sparse card if present.  
- **Trajectory (optional):** 4–6 plies toward English Attack *or* pure developing line — labeled illustrative.  
- **LLM:** 1 — trade-offs (flexibility / Bb5 / …b5 vs faster development).  
- **Engine:** 0 unless asked soundness.  

### 10.3 Less common subvariation — no concept card

- **Retrieve:** exact catalog name if any; ancestry; **no** variation card.  
- **Compute:** DVE vs parent + LCA sibling; structure gates.  
- **Infer:** commitments only; if thin, say “specialized move-order; main ideas still from [parent].”  
- **LLM:** 1 grounded; forbid fake deep theory.  
- **Engine:** 0.  

### 10.4 Obscure named opening (e.g. Grob)

- **Retrieve:** catalog name if present; few/no cards.  
- **Compute:** fingerprint (king safety / undeveloped / flank pawn).  
- **LLM:** 1 cautious; optional general knowledge with uncertainty.  
- **Engine:** 0–1 only if user asks evaluation.  

### 10.5 Similar pawns, different pieces — Dragon vs Accelerated Dragon

- **Retrieve:** both identities; LCA earlier than “one ply.”  
- **Compute:** peer DVE — move-order (…d6 timing, Nf6 presence), undev differences.  
- **Cards:** fianchetto / Open Sicilian structure.  
- **LLM:** 1 — what is gained by accelerating vs delaying …d6 (and Yugoslav-type contact risk as hypothesis if trajectory supports).  
- **Engine:** 0 default.  

### 10.6 Idea depends on tactics — Poisoned Pawn–type

- **Retrieve:** sparse pack if exists; else identity + DVE thin.  
- **Investigate:** Threat/Tactics/ReviewMove under budget (often 1–2 skills).  
- **LLM:** 1 synthesis **after** evidence.  
- **Verify:** tactical claims.  
- **Calls:** 1 LLM (+ possible revision); 1–2 engine-backed skills.  

### 10.7 Outside opening-name catalog

- **State:** `outside_catalog_coverage` / `theory_status=unknown|statistically_common`.  
- **Retrieve:** `last_historical_match` as history only; structure cards if gates pass.  
- **Compute:** Core snapshot; optional Explorer “humans play…”.  
- **Fallback:** Phase 6 skill if forcing/unclear.  
- **LLM:** 1 — no invented opening name.  
- **Engine:** as routed.  

---

## 11. Final assessment (independent)

### Is Derived Variation Evidence worth implementing?

**Yes — as a computed evidence layer, not as a surrogate encyclopedia.**  
It cheaply answers “what did this line change on the board?” and powers contrast. It does **not** fully solve “distinctive strategic purpose” by itself (feasibility showed many branch diffs are subtle).

### Can existing Core support it without substantial changes?

**Yes.** `structure_snapshot`, `relationship_diff`, mobility, piece maps suffice for v1. Optional helpers only.

### Are representative trajectories necessary?

**Necessary for a subset of explanations** (plans that appear later); **not** for every naming question. Implement as **lazy, capped, labeled illustrative** — not a second theory DB.

### Cheapest architecture that still gets broad conceptual coverage

```text
CC0 catalog states (§1)
+ on-demand/lazy DVE + LCA contrast (§2–4)
+ family/structure cards with gates (§6)
+ selective short trajectories (§5)
+ 1-shot LLM synthesis with claim-light prompting (§8)
+ gated Phase 6 skills
+ player recommendations
+ optional Explorer stats
```

### Limitations that remain

- Interpretive “why” still partly LLM/cards.  
- Catalog ≠ theory completeness.  
- Bad contrast partners / trajectory bias.  
- Sharp compensation stories need skills.  
- Cannot honestly promise book-author depth for every ECO leaf.

### Remove or defer

| Defer / remove from v1 | Why |
|---|---|
| Full offline SF for all EPDs | Cost without proportional teaching gain |
| Offline LLM essays for all names | Poison-cache risk |
| Mandatory trajectories everywhere | Context/latency | 
| Heavy Wikibooks RAG | License/product decision |
| Binary leave-book as theory oracle | Replace with §1 states |
| Treating DVE as proving purpose | Epistemic error |

**Keep:** catalog-state model, DVE, LCA contrast, lazy fingerprints, sparse cards, selective trajectories.

### Challenge to the proposal

The risk in Round 2 enthusiasm is **over-believing mechanical fingerprints**. Building DVE everywhere without trajectories/cards will still yield answers that sound more precise than they are (“Black played …a6, therefore the idea is flexibility”)—better than generic center/develop/castle, but still shallow. **Budget curated insight where students actually ask**, and use DVE to **constrain** LLM invention, not to **replace** conceptual knowledge.

### Revised Phase 7 sequence

| Step | Scope |
|---|---|
| **7A** | Catalog index + **OpeningCatalogState** (§1) + `opening_context` tool + cheap intent routing |
| **7B** | On-demand DVE + LCA contrast API (Core-only) + lazy fingerprint cache |
| **7C** | Family/structure cards + gates (grow by usefulness) |
| **7D** | Selective illustrative trajectories + optional Explorer |
| **7E** | Player recommendations + sparse high-value variation cards |
| **7F** | Sharp-line investigation glue (budgets) + optional licensed text |

Eval gates per step: naming/state accuracy; contrast usefulness; latency SLOs; hallucination audits on “why this variation” questions **with and without** cards.

---

## Decision prompts for finalization

1. Accept **catalog-state ≠ theory-status** split?  
2. Accept DVE as **evidence**, with explicit ban on purpose inference?  
3. Trajectories: lazy selective vs none in 7A–B?  
4. Fingerprint cache strategy: C (lazy) first, optional A warmup?  
5. Card growth: metric-driven, no fixed ceiling?

---

*Consultation only. No Phase 7 implementation, no cumulative-eval restart, no model change.*

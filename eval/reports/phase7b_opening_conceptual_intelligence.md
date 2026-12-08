# Phase 7B — Opening Conceptual Intelligence

**Branch:** `jitarth/phase7b-opening-conceptual`  
**Commit:** `5eaa866`  
**Base:** Phase 7A `fbc9dd5` on `jitarth/phase7a-opening-foundation`  
**Status:** Validated implementation checkpoint (no Phase 7C routing; no LLM change; no deferred-eval restart)

---

## A. Phase 7A correctness corrections

### En passant position keys

Phase 7A documented “legally relevant” EP identity but used `board.epd(en_passant="fen")`. After `1.e4`, `"fen"` retains `e3` even though no legal EP capture exists, which would split equivalent positions in the graph.

**Fix:** `keys.position_key` now uses `en_passant="legal"`. `POSITION_KEY_VERSION = "ep_legal_v1"` versions fingerprint cache keys. Graph rebuild invalidates the fingerprint cache in place (so imported cache references stay consistent).

| Metric | Phase 7A (`fen` EP) | Phase 7B (`legal` EP) |
| --- | ---: | ---: |
| Catalog entries | 3865 | 3865 |
| Unique position keys | 8059 | **7983** |
| Edges | 8243 | **8192** |
| Illegal during build | 0 | 0 |

Equivalent positions with irrelevant EP targets now merge. Genuine legal EP (e.g. target `d6` with legal `exd6`) is retained. Pseudo-legal EP that fails king safety is cleared by python-chess `"legal"` semantics (covered in tests).

### Context size

Example Phase 7A `opening_context` for a short Italian line: **~17.9 KB** (previously reported ~19.6 KB; varies with continuations/DVE). Phase 7B adds question-specific **compact projections** typically **~7–11 KB** (investigation projection up to ~13 KB), without dropping internal access to richer 7A packages (`include_base_7a` / separate `opening_context` call).

---

## B. Knowledge representation

Lightweight `OpeningConcept` dataclass (`openings/knowledge/schema.py`):

- Stable `id`, `scope` (`general` | `opening_family` | `structure` | `conditional_plan` | `variation`)
- `applicability_band` (`opening_description` | `future_typical` | `current_board`)
- Family / variation / structure bindings
- Hard `required_structure_ids` / `forbidden_structure_ids`
- Soft `question_tags` (never override failed hard predicates)
- Objectives, plans both sides, preconditions, disconfirming evidence, placements, breaks, tactics, trade-offs, exceptions
- `needs_live_investigation`, provenance, `validation_status`, `version`
- Compact `to_wire(compact=True)` for LLM projections

Library v1: **47** concepts (24 family, 12 structure/plan, 10 variation, 1 general). No graph DB / vector DB / extra engine / LLM agent.

---

## C. Opening-family coverage

Explicit `families.py` associations use name tokens with excludes (not naïve ECO / prefix-only). Multiple families allowed.

Initial family set includes Italian, Ruy, Scotch, Four Knights, Sicilian, French, Caro-Kann, Scandinavian, Pirc/Modern, Alekhine, QGA/QGD, Slav, KID, Grünfeld, Nimzo, Queen’s Indian, Catalan, Benoni/Benko, Dutch, English, Réti, London, King’s Gambit, Center/Danish.

**Catalog name → ≥1 curated family association:** ~**74.9%** of 3865 entries. Remaining entries still receive identity + DVE + optional general concepts; absence of a family card is explicit uncertainty, not invented coverage.

---

## D. Structure recognition

Deterministic recognizers in `structures.py` (Core `file_pawns` / `isolated_pawns` helpers reused):

IQP, hanging pawns, Carlsbad, Maróczy, Hedgehog, Scheveningen, Open Sicilian, French chain / Exchange, KID locked, Benoni, Stonewall, open center, Italian/Spanish e4–e5 center.

Each match reports `exact` | `approximate` | `related`, mechanical facts, `missing_for_exact`, and a caution that structure ≠ licensed plan. Overlaps allowed. Approximate matches never described as exact. Current-board plan concepts require **exact** structure ids.

---

## E. Conditional plans

Structure-scoped concepts encode conditional hypotheses (objectives, both-side plans, breaks, disconfirmers, live-investigation flags). Examples: Carlsbad minority attack, IQP activity/blockade, Maróczy restriction/liberation, Scheveningen breaks, French chain, KID locked race, hanging pawns, Stonewall, Benoni.

Legal pawn advances from DVE remain mechanical samples — not automatic strategic justification.

---

## F. Variation-specific concepts

Sparse cards only where family/structure are insufficient: Najdorf vs Classical, Dragon vs Accelerated, Sveshnikov/Lasker-Pelikan, Scheveningen vs Najdorf move orders, French Advance vs Exchange, quiet vs sharp Italian, Open vs Closed Ruy, QGD Exchange/Carlsbad path, Grünfeld central pressure, King’s Gambit sharpness.

Activation requires distinctive name substrings and/or (tag ∧ family) and/or explicit structure binding — not family membership alone.

---

## G. Applicability and inheritance

`retrieve_concepts` separates:

1. **opening_description** — how the opening is typically understood  
2. **future_typical** — plans/structures that may arise later (not current facts)  
3. **current_board** — hard structure predicates on the present position  

Hard required structures cannot be overridden by tags/family. Board evidence suppresses contradicted plans (e.g. Carlsbad question on a dissolved skeleton). Early Italian can surface future central plans without claiming a formed Carlsbad/IQP.

---

## H. Representative trajectories

`trajectories.py`:

- Bounded DFS on catalog graph edges (cycle-protected), legal replay validated  
- Catalog defining paths for exact identities  
- Sparse curated illustrative lines with explicit provenance (`curated_illustrative_textbook_line`)  
- Structure deltas start→end; optional peer DVE (mechanical only)

Kinds labeled: `catalog_defining` | `catalog_descendant` | `curated_illustrative`. No frequency / “best” / “forced” claims. No Explorer dependency; no engine precomputation.

---

## I. Knowledge provenance and validation status

Default provenance: `established_opening_concept` / standard pedagogy patterns; `validation_status = SOURCE_SUPPORTED_DRAFT`. Not auto-promoted to trusted/expert-reviewed. `needs_live_investigation` set on sharp/soundness-sensitive cards. No fabricated human approval. No proprietary course scrape.

---

## J. Worked examples (deterministic evidence packages)

Diagnostics: `eval/reports/_phase7b_diagnostics.json` (22 cases). Summary:

| # | Case | Distinctive retrieval |
| --- | --- | --- |
| 1 | General Italian | `fam_italian_ideas`, quiet/sharp variation, future Italian center |
| 2 | Quiet vs sharp Italian | Pianissimo exact Italian center vs sharper related center |
| 3 | Najdorf vs Classical | Open Sicilian exact; Najdorf/Classical (+ Scheveningen move-order on Najdorf) |
| 4 | Dragon vs Accelerated | `var_dragon_vs_accel` + Sicilian family |
| 5 | Sveshnikov | `var_sveshnikov` on Lasker-Pelikan/Sveshnikov path |
| 6 | QGD Exchange / Carlsbad | Future QGD exchange path; exact Carlsbad FEN → `struct_carlsbad_plans` |
| 7 | IQP cross-family | Exact IQP → reusable `struct_iqp_plans` without family essay |
| 8 | French Advance vs Exchange | Chain vs exchange structures + variation card |
| 9 | KID locked vs early | Exact locked plans vs early family-only (no false current lock) |
| 10 | Grünfeld | Family + central-pressure variation card |
| 11 | Sharp gambit | King’s Gambit + live-investigation flag |
| 12 | Latvian (no dedicated card) | Sparse general / related open-game structure only |
| 13 | Grob (obscure) | General development caution only |
| 14 | Off-catalog | Coverage outside catalog; uncertainty preserved |
| 15 | Family vs board | French chain facts dominate; Italian/Carlsbad tags do not invent those plans |
| − | Dissolved Carlsbad negative | No Carlsbad plan applicability |

All packages: `llm_calls=0`, `stockfish_searches=0`.

---

## K. Context projections and computational overhead

API: `conceptual_opening_context(projection=...)` with projections:

`opening_identification`, `general_opening_explanation`, `variation_explanation`, `variation_comparison`, `structure_and_plan`, `opening_recommendation`, `position_specific_investigation`.

Measured on Italian `e4 e5 Nf3 Nc6 Bc4 Bc5` (representative):

| Projection | Bytes | Timing |
| --- | ---: | ---: |
| opening_identification | ~7.7 KB | ~0.6 ms |
| general_opening_explanation | ~10.4 KB | ~1.5 ms |
| variation_explanation | ~9.0 KB | ~1.5 ms |
| variation_comparison | ~10.4 KB | ~1.5 ms |
| structure_and_plan | ~8.0 KB | ~1.4 ms |
| opening_recommendation | ~8.3 KB | ~0.6 ms |
| position_specific_investigation | ~12.8 KB | ~3.3 ms |
| Phase 7A full `opening_context` | ~17.9 KB | — |

Component latency (same machine): structure ~0.2 ms, retrieve ~0.6 ms, trajectories ~1.1 ms, full conceptual context ~1.5 ms.

Library size: 47 concepts. Memory: in-process library + existing graph; no new external stores.

**Naming coverage ≠ curated conceptual coverage ≠ generalized evidence availability** — stated explicitly in uncertainty fields.

---

## L. Regression results

- `services/chess-engine/tests/openings/`: **33 passed** (7A + 7B)
- `services/chess-engine/tests/` (full): **all passed** after allowing the `openings` architecture layer
- `services/coach/tests/`: **104 passed**
- `packages/analysis-schema/tests/`: **68 passed**, 34 skipped

Negative controls covered in 7B tests: dissolved Carlsbad, incomplete Maróczy, hard gate vs tags, off-catalog fallback, EP legal/irrelevant/illegal cases.

---

## M. Remaining conceptual coverage gaps

- ~25% of catalog names lack curated family association (still identifiable + DVE)
- Many named subvariations have no variation card (by design) — combine family + structure + DVE + trajectories
- Structure recognizers are feature-based approximations; edge cases (transitional skeletons) remain provisional
- No statistical “typicality” for catalog descendants
- Soundness of gambits / sharp sacrifices still requires live investigation (Phase 7C+)
- Expert review of SOURCE_SUPPORTED_DRAFT library not completed (not blocking this checkpoint)

---

## N. Phase 7C integration readiness

**Not implemented in 7B** — readiness notes only:

| Question type | Likely path |
| --- | --- |
| Opening ID / “what opening is this?” | Direct synthesis from compact `opening_identification` projection |
| General / variation explanation / comparison | Direct synthesis from conceptual context + optional trajectories |
| Structure/plan “what should I do here?” | Conceptual context + hard applicability; may gate Phase 6 skills if `needs_live_investigation` |
| Recommendation / repertoire | Prefer description-band concepts; avoid inventing rankings without practice/soundness channels |
| Position-specific tactics/soundness | Further investigation (engine / threat / verification skills) |

Evidence to LLM: selected projection only (identity slice, structure matches, applicable/suppressed concepts, compact DVE, optional short trajectories, uncertainty, provenance). Richer 7A/DVE retained server-side.

Reuse Phase 6: verification/claims for mechanical statements; conditional knowledge patterns already mirrored; threat/strategic skills when investigation flagged.

Interpretive vs mechanical: DVE/structure matches mechanical; plans/trade-offs interpretive (`SOURCE_SUPPORTED_DRAFT`). Measure LLM+engine overhead only in 7C.

---

## O. Changed files, branch and commit

**Branch:** `jitarth/phase7b-opening-conceptual`

Primary additions/changes under `services/chess-engine/chess_service/openings/`:

- `keys.py` — legal EP + version bump  
- `cache.py` — in-place invalidation  
- `knowledge/` — schema, families, structures, library_v1, retrieve  
- `trajectories.py`, `conceptual_context.py`  
- `context.py`, `__init__.py` hooks  
- `tests/openings/test_phase7b_conceptual.py`  
- `eval/reports/phase7b_opening_conceptual_intelligence.md`  
- `eval/reports/_phase7b_diagnostics.json`

**Commit:** `5eaa8663b8f0a3fe1482861e3aa6565e2847cd6e`

# Phase 7A — Opening Foundation and Variation Evidence

**Status:** Implemented and validated  
**Branch:** `jitarth/phase7a-opening-foundation`  
**Base:** `7ccb571` (Phase 6D.3 + deferred cumulative eval)  
**Feature pin preserved:** `79b5621` (Strategic Reasoning) remains an ancestor  

---

## Implementation summary

Phase 7A delivers a **deterministic opening identity + mechanical evidence layer** inside the chess-engine service:

1. **Pinned CC0 catalog** — full `lichess-org/chess-openings` TSV import (all valid entries).  
2. **Position graph** — named + intermediate positions, UCI edges, transpositions.  
3. **Multi-channel catalog state** — identity ≠ coverage ≠ historical practice ≠ soundness.  
4. **Derived Variation Evidence (DVE)** — Core-backed fingerprints and parent-ply diffs.  
5. **Contrastive analysis** — shared-reference comparison without assuming a unique LCA; peer deltas (not single-move `relationship_diff` misuse).  
6. **`opening_context` package** — compact JSON for Phase 7B/7C; **0 LLM / 0 Stockfish**.  
7. **Bounded in-memory fingerprint LRU** (512); no persistent disk cache required.

HTTP coach-loop wiring is intentionally deferred to **Phase 7C** (library-first checkpoint).

---

## Dataset provenance and licensing

| Field | Value |
|---|---|
| Source | https://github.com/lichess-org/chess-openings |
| Revision | `48a8c0e733facfdc9a3723fe882e51ec28014074` |
| License | **CC0-1.0** (`COPYING.txt`) |
| Local path | `services/chess-engine/data/openings/lichess_chess_openings/` |
| Pin metadata | `PIN.json`, `SHA256SUMS`, `data/openings/README.md` (update recipe) |

**Measured ingest:** **3,865** catalog entries; **0** illegal replays; **0** skipped rows.

ECO codes are **not** treated as unique variation keys. Stable ids are `lo_<sha1(eco\\nname\\npgn)[:16]>`.

---

## Architecture and data contracts

### Modules (`services/chess-engine/chess_service/openings/`)

| Module | Role |
|---|---|
| `catalog.py` | TSV parse + `OpeningEntry` |
| `graph.py` | Position graph + singleton `get_graph()` |
| `keys.py` | EPD position keys (no move counters) |
| `identity.py` | `identify_opening` → `OpeningCatalogState` |
| `dve.py` | Fingerprints, entry DVE, peer deltas |
| `contrast.py` | Contrast packages |
| `context.py` | `opening_context(...)` |
| `cache.py` | Bound LRU |
| `build_catalog.py` | Validation CLI → `data/openings/built/catalog_metrics.json` |

### Position identity

Keys use `board.epd(en_passant="fen")`: placement, side to move, castling, legally relevant EP. **Halfmove/fullmove excluded.** Repetition history is not part of the key (documented in `keys.py`).

### Catalog-state channels (`OpeningCatalogState`)

- **Identity:** exact named hits (possibly multiple), compatible identities, last historical match, ancestry, `identity_status`.  
- **Coverage:** `represented` / `intermediate_recorded` / `outside_catalog_coverage` + `recorded_continuation_available` + `reentered_catalog`. Unnamed intermediates on recorded paths are **not** “outside coverage.”  
- **Historical practice:** channel present; Phase 7A default `not_retrieved` (Explorer later).  
- **Soundness:** always `not_investigated` here — catalog ≠ theory quality.

FEN-only mode never invents move history (`played_sans=null`, `identification_mode=fen_only`).

### DVE

Reuses `structure_snapshot`, `snapshot_relationships` / `relationship_diff`, `piece_mobility`, material helpers. Emits explicit `epistemic_caution` separating mechanical facts from strategic purpose.

### Contrast

Selects deepest **shared defining-path key** by default; discloses basis; `unique_lca_assumed=false`. Peer defining positions use `peer_snapshot_delta`, not move-diff semantics.

### Phase 7B hooks

`opening_context["phase_7b_hooks"]` exposes family candidates, variation entry ids, position key, and empty `applicable_concept_ids` for future card binding. Recorded one-ply catalog continuations are labeled `recorded_catalog_continuation` (not “best” / “forced”).

---

## Worked examples (engineering)

| Case | Result |
|---|---|
| Italian paths | History identification finds Italian/Giuoco lineage |
| Najdorf vs Classical | Contrast builds shared reference + peer piece-map deltas |
| Dragon vs Accelerated | Contrast runs; may share earlier ancestor than one ply |
| Scheveningen / Sveshnikov / QG / French / KID | Present in catalog (name search) |
| Amar Opening | Obscure named line resolves after `1.Nh3` |
| Intermediate `1.e4 e5 2.Nf3` | `intermediate_recorded` / represented — not outside |
| FEN-only Open Sicilian | Identifies without fabricating SAN history |

---

## Actual computational overhead

From `data/openings/built/catalog_metrics.json` + `perf_measurements.json` (measured on this machine):

| Metric | Measured |
|---|---|
| Catalog entries | **3865** |
| Unique position keys | **8059** |
| Named position keys | **3865** |
| Intermediate/start keys | **4194** |
| Edges | **8243** |
| Parse time | **0.29 s** |
| Graph build | **0.92 s** (full reload ~**1.20 s**) |
| Identify (10-ply Sicilian) | p50 **~0.27 ms** |
| Fingerprint uncached | p50 **~0.90 ms** |
| DVE along entry | p50 **~1.3 ms** |
| Contrast Najdorf vs Classical | p50 **~4.1 ms** |
| Example `opening_context` JSON | **~19.6 KB** |
| LLM calls / SF searches | **0 / 0** |

Preliminary consultation estimates (~0.8 ms/fp, ~3.7k lines) are consistent with these measurements.

---

## Regression tests

```text
pytest tests/openings/test_phase7a_catalog.py  → 16 passed
pytest tests/rules/test_rules_core.py tests/rules/test_relations.py → 36 passed
```

---

## Known limitations

- No Explorer/historical-practice population yet.  
- No HTTP `/v1/opening-context` in 7A (library API only).  
- No opening-family/structure **concept cards** (7B).  
- No coach tool / intent router (7C).  
- Multi-name keys metric is currently **0** for this pin (dataset may still have shared intermediates).  
- DVE does not explain strategic purpose by itself (by design).

---

## Phase 7B readiness

Ready to attach:

- Family / structure / sparse variation cards via `phase_7b_hooks` + structure fingerprints.  
- Applicability gates that read `dve.fingerprint.structure`.  
- Pedagogical trajectory selection over `recorded_continuations` + future illustrative paths.

Do **not** auto-promote LLM prose into trusted cards.

---

## Changed files (primary)

- `services/chess-engine/chess_service/openings/**`  
- `services/chess-engine/data/openings/**`  
- `services/chess-engine/tests/openings/**`  
- `eval/reports/phase7a_opening_foundation_and_variation_evidence.md`  
- Related architecture consult notes (if committed): `phase7_opening_intelligence_architecture_*.md`

---

## Stopping point

Phase **7A complete**. Do not start 7B in this checkpoint. Cumulative eval remains deferred. LLM unchanged.

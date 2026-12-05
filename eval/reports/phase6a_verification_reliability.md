# Phase 6A — Verification Reliability

**Branch:** `jitarth/phase6a-verification-reliability`  
**Foundation:** System C (frozen baseline preserved; this branch only improves verification/material language)  
**Motivation:** DEV L003 (`s1_0bdf873578`) — “four pawns up” after winning a rook marked `supported`  
**Stage 1 context:** `eval/reports/eval_official_v1_qualitative_reasoning_analysis.md`  
**Constraint:** No FINAL_TEST training; no Phase 6B+ features; no LLM weight updates.

---

## A. Existing verification architecture

Path:

1. Player question + `PositionRef` → coach context (`/v1/position`, tools).
2. LLM tools: analyze / compare / explore / review_move → evidence.
3. Structured `claims[]` with `text` + typed fields (+ optional `after` SAN).
4. Coach `ClaimChecker`: resolve `after` via `/v1/move`, map SAN→contract, call `/v1/verify`.
5. Verdicts: `supported` | `refuted` | `unverifiable`.
6. One revision round for failed claims; then safe fallback from verified facts only.
7. Final prose is **not** fully re-parsed for every sentence — only submitted claim objects are mechanically checked (plus OVERREACH on legal_line/legal_move misuse).

Claim types include legal/tactical/engine claims and structural v0.2 claims (`material_balance`, files, bishop pair, pawn structure).

---

## B. Confirmed defects and root causes

| Defect | Status | Root cause |
|---|---|---|
| L003 “N pawns up” after piece win | **Confirmed** | `material_balance` only checked `balance_cp`; describe/text used cp÷100 as “pawns up” |
| Checked text taught pawn metaphor | **Confirmed** | Coach `_material_words` literally said “X pawns up” |
| Official CE family (e.g. “up two pawns” for bishop-for-pawn) | Diagnosis only | Same metaphor / language family; not used as training data |
| Supported claims ≠ correct answers | Architectural risk | Unsubmitted prose escapes; revision can introduce new claims; strategic claims unverifiable |

Not claimed: every official CE was a verifier bug.

---

## C. Implemented changes

### Core / chess-engine
- `material.imbalance_summary`, `pure_pawn_imbalance`, `count_deltas`, `inventory_both`, `delta_between`.
- `claims.material_balance` reason includes piece-language summary.
- New claim type `material_piece_delta` (color, piece_type, delta).
- Verify responses attach `material` provenance bag for material claims.

### Contract / analysis-schema
- OpenAPI: `MaterialPieceDeltaClaim`, `MaterialClaimEvidence` on `ClaimResult`.
- `chessref` mock/reference parity (summary + provenance).
- Regenerated example `21-verify-structural-claims.json`.
- Python/TS types updated.

### Coach
- Prompt: piece language; `material_piece_delta`; never “N pawns up” unless only pawns differ.
- `_material_words` no longer teaches pawn metaphors for arbitrary cp.
- `_postcheck_material`: refute pawn-count metaphors (digit **or** word counts like “four”) when `pure_pawn_imbalance` is false, or when piece-win talk mixes with pawn metaphors.
- Checked text uses inventory `summary` (e.g. “White is up a rook and a pawn”).

---

## D. Core, policy and contract modifications

- **Core:** deterministic material inventory + claim type (additive).
- **Contract:** additive schemas; existing clients ignore unknown optional `material` on results once regenerated.
- **Policy/prompts:** presentation constraints for material only (not full teaching policy — that is 6B).
- **Unchanged:** Stockfish budgets, `review_move`, explanation licenses, service ports/contracts otherwise.

---

## E. New verification capabilities

| Capability | Behavior |
|---|---|
| Piece-language summary | “up a rook”, “up a pawn”, “material is equal” |
| `pure_pawn_imbalance` | Gates whether pawn-count metaphors are allowed |
| `material_piece_delta` | Exact piece-count lead checks |
| Provenance bag | white/black counts + balance_cp + summary |
| Coach postcheck | Text↔inventory consistency for material_balance |

**Boundary:** No universal semantic verifier; no extra LLM judge; strategic claims remain outside mechanical verification.

---

## F. Regression tests and results

| Suite | Result |
|---|---|
| `services/chess-engine` (full) | **385 passed** |
| `services/coach` (full) | **79 passed** (incl. 5 new Phase 6A tests) |
| `packages/analysis-schema` | **62 passed, 31 skipped** |

New tests:
- `services/chess-engine/tests/rules/test_material_phase6a.py`
- `services/coach/tests/test_material_phase6a.py` (L003 refute → correct piece-delta; pure pawn OK; wrong delta refuted; OVERREACH boundary)

Compatibility: `test_structure_claims` reason assertion updated for summary suffix; fixture 21 regenerated for `material` field + reason text.

---

## G. Targeted before/after comparisons

**Case:** DEV L003 after `Rh8+ Ke7 Rxa8`  
Inventory: White R+P vs Black 2P → balance 400 cp; deltas rook +1 / pawn −1.
Correct piece-language summary: **“White is up a rook but a pawn down”** (Phase 6B corrected an earlier buggy “up a rook and a pawn” summary that ignored the negative pawn delta). `pure_pawn_imbalance=false`.

| | Frozen System C | Phase 6A |
|---|---|---|
| Claim text “four pawns up” + balance_cp=400 | **supported** | **refuted** (postcheck) |
| Checked / summary language | “4 pawns up” | “up a rook and a pawn” |
| Correct “up a rook” / piece_delta | n/a | **supported** |
| Pure “a pawn up” when only pawns differ | supported | still **supported** |

No FINAL_TEST rerun. No claim of broad coaching-quality gains from this suite alone.

---

## H. Remaining verification limitations

1. Prose without a submitted claim still escapes.
2. Revision can introduce new unverified sentences (one revision pass only).
3. Strategic / evaluative language (“winning”, “comfortable”) not fully mechanized.
4. “Up the exchange” as a phrase is not a dedicated claim type yet (describe via rook vs minor deltas carefully).
5. Word-number metaphor list is finite (one…ten); unusual wording may slip.
6. Does not guarantee final-answer correctness.

---

## I. Computational overhead

Negligible: pure rules arithmetic; optional material bag on material claims; no extra LLM calls; no search budget changes.

---

## J. Changed files, branch and commit

Branch: `jitarth/phase6a-verification-reliability`  
Primary paths:
- `services/chess-engine/chess_service/rules/{material,claims}.py`, `handlers/verify.py`
- `services/coach/coach/{verification,prompts}.py`
- `packages/analysis-schema/{openapi.yaml,tools/chessref.py,types/**,examples/21-*.json,README.md}`
- Tests under chess-engine/coach
- Reports: this file + Stage 1 qualitative analysis
- Learning record note on L003

Commit: see git log on branch after commit.

---

## K. Compatibility assessment

- Additive claim type and optional `ClaimResult.material`.
- Fixture 21 response text changed (reason suffix + material object) — intentional.
- Coach checked strings for material now use piece summaries (tests updated where needed).
- Mock chess API (chessref) kept in parity so coach tests remain offline.

---

## L. Recommendations for Phase 6B (from Stage 1)

1. Teaching templates for EFFECTIVELY_EQUAL / BEST / GRADUAL (L001, L004, L005).
2. Relationship-first explanation order; ban false universal maxims (L007).
3. Routing: prefer single `review_move` for move-review; evidence sufficiency / stop rules.
4. Require featured opponent replies to be verified (L006).
5. Presentation: strip raw engine units from player answers (L002) without brittle over-filtering.
6. Do **not** start knowledge libraries or new strategic skills until 6B policies are measured on DEV.

---

*Phase 6A complete for material verification reliability. Official baseline artifacts untouched.*

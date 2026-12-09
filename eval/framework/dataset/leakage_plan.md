# Dataset construction and leakage-prevention plan

**Protocol:** v1.0  
**Preserved dataset:** original 118 cases, version `2026-11-23.1`, splits DEV=83 / TEST=35

---

## 1. Preserve membership

Do not silently change S1–S4 membership or case IDs. Historical B/C results remain attached to these IDs.

---

## 2. Role remapping for new claims

| Historical role | Protocol v1.0 role |
|---|---|
| DEV (83) | DEVELOPMENT (may also seed HUMAN_FEEDBACK_LEARNING / VALIDATION subsets) |
| TEST (35) | **HISTORICAL_TEST** for any new confirmatory narrative after this redesign |

**Rationale:** TEST was used for Phase 5 automatic comparison and Phase 6 design recommendations. Redesigning the rubric does not make those positions unseen again.

---

## 3. Fresh FINAL_TEST

**Status:** built as `final_test_v1.0` — **60 cases** (15×S1–S4), seed `20261126`.  
Artifacts: `eval/dataset/final_test_v1/`. Roles overlay: `eval/dataset/roles_v1.json`.

**Proposed sample size (satisfied):** **40–60 new cases**, stratified similarly to S1–S4 proportions, independently selected after protocol approval.

**Why not rely on n=35 alone:**
- Paired B/C comparisons on 35 cases have limited power; S3 (n=6) cannot support stratum significance.
- Extra raters on the same 35 cases increase annotation reliability, **not** the number of independent chess positions.
- Fresh holdout is required for confirmatory claims under protocol v1.0.

**Practical minimum for pilot claims:** keep using DEV; do not claim generalization from pilot.

---

## 4. Leakage controls

Before splitting new cases:

1. Normalize FEN (castling/ep/halfmove if needed for identity).
2. Cluster near-duplicates: identical FEN, transposition, same source game, puzzle variations.
3. Split **by cluster**, never by individual near-duplicates across roles.
4. Record `source_game_id` / `lichess_puzzle_id` / licensing in metadata.
5. Audit: no FINAL_TEST cluster appears in DEVELOPMENT or LEARNING.

---

## 5. Case metadata (required fields)

Stable case ID, dataset version, split/role, source + license, FEN, move history, side to move, user question, reviewed move (if any), player level/profile, task category, concept tags, difficulty, reference evidence, essential/optional concepts, acceptable alternatives, known incorrect claims, applicable metrics.

**Reference annotations must be independent of System C licenses/anchors.**

---

## 6. Extensible taxonomy (planned, not all built now)

Current strata remain S1–S4. Planned extensions: threat detection, candidate generation, strategic planning, openings, endgames, full-game review, player-specific coaching, underspecified questions, negative controls.

Build only strata that current systems can fairly evaluate until capabilities expand.

---

## 7. Detailed-annotation subset

Choose a predefined representative subset **before** examining comparative results for claim-level / concept annotation. Document coverage and limitations in the experiment report.

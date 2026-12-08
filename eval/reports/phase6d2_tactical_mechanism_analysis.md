# Phase 6D.2 — Tactical Mechanism Analysis and Chess Relationship Investigation

**Branch:** `jitarth/phase6d2-tactical-mechanism-analysis`  
**Foundation:** Phase 6D.1 `4f12704`  
**Constraint:** No FINAL_TEST learning/tuning; no extra agents; no weight updates; no eval redesign; no full Strategic Reasoning skill.

---

## A. Phase 6D.1 audit and bounded corrections

### Audit (reuse)

Threat Analysis already provided: candidate generation (checks/hanging/loose/pins + engine seed), defense MultiPV sampling, material deltas, mate detection, STM/`after_move`/`opponent_pressure` objectives, server budgets, coach tool + toggle, ReviewMove coexistence.

**Reused directly (no duplication):** `investigate_threat_candidate`, `candidate_threat_moves`, material snapshots, defense sampling — composed under a shared budget.

### Corrections

1. **Semantics / forcedness**  
   - Status `supported` → `supported_vs_sampled_defenses`.  
   - Added `consequence_kind`, `forcedness_claim: "none"`.  
   - Semantics clarify sampled ≠ exhaustively forced; reserved `exhaustively_established_consequence` is not claimed.

2. **Opponent pressure**  
   - Explicitly limited to in-check + hanging own pieces.  
   - Notes: not exhaustive opponent-threat detection; not a verified tactical intention beyond those facts.

3. **Provenance**  
   - Shared `SharedBudget` records search metas (`id`, role, nodes, engine, …) aligned with ReviewMove-style provenance.  
   - Responses include `searches`.

4. **Composition safety**  
   - Nested Threat Analysis accepts an injected `SharedBudget` so Tactical Mechanism cannot reset a fresh threat budget.

---

## B. Architecture and contract

| Layer | Artifact |
|---|---|
| Skill | `skills/tactical_mechanism.py` |
| HTTP | `POST /v1/analyze-tactics` |
| Schema | `AnalyzeTacticsRequest` / `AnalyzeTacticsResponse` (v0.3.0 additive) |
| Coach | `analyze_tactics` tool; `COACH_TACTICAL_MECHANISM` / `Settings.tactical_mechanism_enabled` |

**Objectives:** `explain_move`, `investigate_hypothesis`, `identify_mechanisms`, `contrast_moves`, `investigate_trapped`.

**Outputs:** structured mechanisms (kind, evidence_level, relationships, optional threat_evidence, diffs) — not coaching prose.

---

## C. Reused and new Core primitives

| Primitive | Status |
|---|---|
| Geometric attacks, alignments, hanging, pins, checks | Existing |
| Material inventory / imbalance_summary | Existing |
| `rules.mobility` | **New** — geometric vs legal move counts, pin flag |
| `rules.relationship_diff` | **New** — before/after hanging/pin/check/material/opened-attack facts (no causal claim) |
| `skills.shared_budget` | **New** — shared engine-call/node accounting + search provenance |

---

## D. Supported mechanism-investigation procedures

| Kind | What it establishes |
|---|---|
| `hanging_capture` | Capture of hanging/loose target + sampled defense outcomes |
| `pin_exploitation` | Absolute/relative alignment linkage; relative ≠ auto material win |
| `fork` | ≥2 enemy targets after move; geometric ≠ winning |
| `clearance_discovery` | Vacated-square alignments / discovered check / new hanging via diff |
| `restricted_mobility` | Mobility + escapes + other-piece resources + optional capture threat |
| `overload_experimental` | **Experimental only** — not reliable; explicitly labeled |

Evidence levels: `geometric_detected` → `legal_established` → `hypothesis_proposed` → `continuation_observed` → `consequence_vs_sampled` → `mechanism_supported_in_scope` / `refuted` / `unresolved`.

Support requires relationship↔consequence linkage under sampled defenses — not motif presence, engine preference, or a single PV alone.

---

## E. Trapped-piece / restricted-mobility semantics

Classifications include: `not_trapped_safe_mobility`, `restricted_but_mobile`, `attacked_with_escape_options`, `cannot_move_but_defended`, `cannot_move_and_hanging`, `apparently_trapped_in_scope`, `apparent_trap_defeated_by_defense`, `restricted_with_material_threat`.

Low legal-move count alone never implies trapped. Escapes and other-piece captures of attackers are sampled (bounded).

---

## F. Contrastive investigation

`contrast_moves` attaches relationship diffs for both candidates plus comparison mechanisms, with explicit caution that diffs do not uniquely identify evaluation causality. Unresolved explanations are preferred over invented strategy.

---

## G. Evidence semantics and provenance

- Facts vs derived relationships vs engine-supported sampled consequences are separated in fields.  
- `forcedness_claim` is always `"none"` for this skill.  
- Searches charged to shared budget appear in `searches`.  
- SAN/UCI associated with the board state of investigation.

---

## H. Skill composition and shared budgets

| Limit | Value |
|---|---|
| Nodes | 80_000 (`tactical_mechanism`) |
| Max engine calls | 10 (shared with nested threat) |
| Max candidates / defenses / hypotheses | 4 / 4 / 4 |

No recursive HTTP. No mandatory extra LLM call.

---

## I. Knowledge and Policy integration

- Knowledge may motivate hypotheses; does not conclude.  
- Policy/prompt: invoke `analyze_tactics` when mechanism explanation is needed and current evidence is insufficient — not after every ReviewMove/ThreatAnalysis.  
- Investigation state counts `analyze_tactics`.  
- Teaching: relationship → exploitation → defenses → short line → consequence → optional local lesson; no forced template; motifs only when useful; sampled ≠ exhaustive.

---

## J. Diagnostic suite

Locked cases: `eval/framework/experiments/phase6d2/diagnostic_cases.json` (12).  
Skill results: **12/12 passed** (`skill_diagnostic_results.json`). Avg ~1.0 engine call/case in this run.

Positive/negative coverage includes pin exploit, irrelevant pin, relative alignment, fork win vs failing geo-fork, clearance, open-line without consequence, trapped-in-scope, safe escape, hanging capture, unresolved contrast, defended-not-hanging.

---

## K. Live-agent comparison

Toggle: `tactical_mechanism_enabled` off (6D.1-like) vs on (6D.2). Knowledge + Threat Analysis on for both.

| Metric | Value |
|---|---|
| Cases | 10 |
| `analyze_tactics` used (6D.2) | **6 / 10** |
| Appropriately unused | irrelevant pin; open-line; hanging (review_move path); defended (threat path) |

Examples:

- **Supported mechanism:** pin exploit / fork / trapped — 6D.2 routes through `analyze_tactics`.  
- **Rejected / failing fork:** geo fork fails — tactics + review.  
- **Irrelevant motif:** strongest-move with visible pin — analyze_position only (both arms).  
- **Unresolved:** Ne5 vs a3 contrast — tactics invoked; uncertainty retained.  
- **Skill unnecessary:** hanging bishop answered via `review_move`+`explore_line` without tactics.

No manufactured human scores. Cost metering may still show `0.0` — not treated as free inference.

---

## L. Computational overhead

Skill diagnostics are cheap (~1 engine call/case average here). Live latency varies by tool stacking; tactics arm sometimes higher when both threats and tactics fire (e.g. winning fork).

---

## M. Remaining limitations / deferred

- No full SEE; overload remains experimental.  
- Quiet long-horizon mechanisms may be missed without engine seed / hypothesis.  
- Defense/escape coverage bounded.  
- Full human-rated coaching lift not established.  
- Phase 6A/6B/6C full live compare still outstanding historically.

---

## N. Proposed Phase 6D.3 Strategic Reasoning scope

Reuse: relationship diffs, mobility, shared budgets, contrastive investigation, hypothesis evidence levels.

New investigations (not motif dumps): pawn-structure hypotheses, weak squares, open files as *plans*, activity/coordination, development races, king safety plans, space/breaks, practical comparisons under uncertainty.

Strategic skill should test plan hypotheses with continuations — not merely list static structure facts.

---

## O. Changed files, branch and commit

**Branch:** `jitarth/phase6d2-tactical-mechanism-analysis`

Primary paths: `skills/{tactical_mechanism,shared_budget,threat_analysis}.py`, `rules/{mobility,relationship_diff}.py`, openapi/mock/example 32, coach tool/config/prompts, `eval/framework/experiments/phase6d2/*`, this report.

---

### Representative traces

| Outcome | Pointer |
|---|---|
| Supported hanging/pin/fork/trap | skill diagnostics; live 6D.2 rows using `analyze_tactics` |
| Rejected free capture / failing fork | `d2_defended_not_hanging`, `d2_geo_fork_fails` |
| Irrelevant motif | live `d2_irrelevant_pin` (no tactics) |
| Unresolved | live `d2_unresolved_mechanism` |
| Skill unnecessary | live `d2_hanging_bishop` (review_move path) |

---

*Phase 6D.2 gives the coach structured evidence for why tactics work — relationships linked to sampled consequences — without claiming exhaustive force or motif-as-proof.*

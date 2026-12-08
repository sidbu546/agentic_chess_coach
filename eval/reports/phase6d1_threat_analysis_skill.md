# Phase 6D.1 — Threat Analysis Skill and Forcing-Move Investigation

**Branch:** `jitarth/phase6d1-threat-analysis-skill`  
**Foundation:** Phase 6C `a425b8a` (`jitarth/phase6c-conditional-chess-knowledge`)  
**Constraint:** No FINAL_TEST learning/tuning; no extra LLM agents; no weight updates; no eval-framework redesign; no full 6D.2/6D.3 skills.

---

## A. Existing threat-related capability audit

| Capability | Status | Where |
|---|---|---|
| Geometric attacks | **Implemented** | `rules.relations.attacked_squares` / `attackers` (pins ignored) |
| Legal captures / moves | **Implemented** | `rules.moves`, `/v1/move`, legal move lists on `/v1/position` |
| Attacked / defended (unpinned) | **Implemented** | `unpinned_attackers`; hanging uses this |
| Hanging / loose pieces | **Implemented** (hanging); **skill-local** (loose = attacker-count > defender-count, not SEE) | `hanging_pieces`; Threat Analysis `_loose_enemy_targets` |
| Absolute / relative pins | **Implemented** as alignments; relative pin ≠ material proof | `alignments`, `absolute_pins`; wire `is_v02_pin` |
| Checks / evasions | **Implemented** | `checkers`, `game_status.in_check`, legal moves under check |
| X-rays | **Implemented** (geometry) | alignments / wire xray facts |
| Material consequences | **Implemented** | `material.balance`, `imbalance_summary`, verify claim types |
| Static exchange (SEE) | **Not implemented** as Core primitive | Skill intentionally avoids claiming full SEE |
| Engine analysis / compare | **Implemented** | `/v1/analyze`, `/v1/compare` |
| Restricted root searches | **Implemented** | `engine.search` `root_moves` |
| Legal continuation exploration | **Implemented** | coach `explore_line`; engine via pushed boards |
| Evidence provenance | **Implemented** for review_move searches | Threat Analysis returns budget + notes (lighter than review search IDs) |
| ReviewMove anchors / licenses | **Implemented** | `/v1/review-move` CONCRETE/GRADUAL/etc. |

**Not duplicated:** ReviewMove remains the move-quality skill. Threat Analysis composes hanging/alignments/material + bounded MultiPV replies.

---

## B. Threat semantics and analytical boundaries

| Term | Operational definition in this skill |
|---|---|
| **Attack** | Geometric or legal attacking relationship. Not proof of material loss. |
| **Potential threat** | Candidate move/idea requiring investigation. |
| **Concrete threat** | Investigated candidate with a supported adverse consequence against *examined* defenses within budget. |
| **Forcing move** | Substantially constrains replies; checks/captures are *candidates*, not automatic forced outcomes. |
| **Forced outcome** | Consequence established against examined alternatives — **not** a raw PV claim. |

Supported threat categories / severities returned: `immediate_mate_threat`, `concrete_material_loss_threat`, `significant_tactical_opportunity`, `defensible_threat`, `potential_unconfirmed`, `no_concrete_threat_established`, plus opponent-pressure kinds (`in_check`, `own_piece_hanging`).

Mate, material, and unresolved outcomes are separated in structured fields (`mate`, `mover_material_gain_cp`, `status`).

---

## C. Skill architecture and contract

- **Core skill:** `services/chess-engine/chess_service/skills/threat_analysis.py`
- **HTTP:** `POST /v1/analyze-threats` (`AnalyzeThreatsRequest` / `AnalyzeThreatsResponse` in `openapi.yaml`, still schema `0.3.0` additive)
- **Coach tool:** `analyze_threats` (toggle `COACH_THREAT_ANALYSIS` / `Settings.threat_analysis_enabled`)

**Inputs:** `position`, `objective` ∈ `{immediate_opportunities, opponent_pressure, after_move, investigate_candidate}`, optional `proposed_move`, `candidate_move`, `focus_squares`.

**Outputs:** structured threats, budget consumption, semantics notes — **not** coaching prose.

---

## D. Candidate generation and prioritization

Bounded generation (max 5 candidates):

1. Legal checks  
2. Captures of hanging enemy pieces  
3. Captures of “loose” pieces (attacker count > defender count)  
4. Captures of pinned enemy pieces (alignment `shields_own_piece`)  
5. Optional engine MultiPV seed moves not already included  

Supplied hypotheses via `investigate_candidate`. Knowledge may motivate coach hypotheses; it does not conclude threats.

---

## E. Threat-consequence investigation

For each selected candidate: legality (implicit), push move, material delta, mate/status, then bounded opponent MultiPV replies (plus recapture of the moved piece when legal). Separates temporary capture gain from net after examined replies. Does **not** infer a win from the first capture alone.

---

## F. Defensive-resource analysis

Examines up to 4 replies. Classifications: `viable_defense` vs `examined_reply`. Scope string always notes non-exhaustiveness. Unsoundness is **not** inferred merely from absence on one PV.

---

## G. Side-to-move and hypothetical-position handling

| Objective | Semantics |
|---|---|
| `immediate_opportunities` | Threats STM can create now |
| `opponent_pressure` | In-check / hanging-own-piece pressure — **no illegal pass** |
| `after_move` | After a **legal** proposed move; prefix recorded |
| `investigate_candidate` | One legal UCI candidate |

Hypothetical-pass is explicitly **not used**. Semantics document that pass is not a legal move and would be misleading (zugzwang, EP, checks).

---

## H. Structured evidence representation

Threat objects include: id, candidate SAN/UCI, kind, threatening side, target, relationships, material before/after (+ `imbalance_summary`), gain_cp, mate, defenses investigated, severity, status, limitations, plus response-level budget and semantics. Compatible with existing Move/Position/GameStatus wire types; threat items allow additive fields (`additionalProperties: true`) rather than a new ontology.

---

## I. Integration with Knowledge, Policy and ReviewMove

- Knowledge remains advisory; Threat Analysis establishes chess evidence.
- Policy / investigation state tracks `threat_analyses` counts and optional hypothesis refs.
- ReviewMove preserved; coach tool surfaces reuse hint when CONCRETE review evidence already exists.
- Tool not required on every BEST/MEANINGFULLY_WORSE path.

---

## J. Computational budgets

Server-owned (not caller-tunable):

| Limit | Value |
|---|---|
| Nodes per search | 80_000 (`threat_analysis`) |
| Max candidates | 5 |
| Max defenses | 4 |
| Max engine calls | 8 |

Budget exhaustion → partial evidence + unresolved notes. No mandatory extra LLM call to execute the skill. Production analyze/compare/review_move budgets unchanged.

---

## K. Material-language regression correction

Phase 6C escape: “two pawns ahead” after a bishop win.

- Expanded `PAWN_METAPHOR` to cover **ahead/behind** formulations (and symmetric orderings).
- Prefer authoritative `material.imbalance_summary` / piece-delta claims over blacklist growth.
- Regression: `test_two_pawns_ahead_after_bishop_win_is_refuted` in `test_material_phase6a.py`.

**Still permissible:** literal pawn-only imbalances (“a pawn up”); conventional value talk via verified `material_balance` when appropriate; engine eval ≠ material count (prompt reinforced).

**Remaining limitations:** metaphorical language beyond the regex; mixed imbalances still rely on structured summaries + claim types; not a universal prose verifier.

---

## L. Positive and negative control results

Locked cases: `eval/framework/experiments/phase6d1/diagnostic_cases.json` (12).  
Skill results: `skill_diagnostic_results.json` — **12/12 passed**.

| ID | Control | Result highlight |
|---|---|---|
| d1_immediate_material | + | `a3b4` capture_hanging, supported, +300cp |
| d1_mating_threat | + | `h5f7` mate |
| d1_attacked_defended / d1_recapture_invalidates | − | Nxe5 investigated; defenses present; not free material |
| d1_safe_escape | − | opponent_pressure without false hanging trap claim |
| d1_counterattack_check | + | `in_check` (FEN includes both kings) |
| d1_threat_after_move | + | prefix `a3b4` |
| d1_quiet_tactical | + | Ng5 investigate completes in budget |
| d1_no_concrete_threat | − | no `capture_hanging` at start |
| d1_geometry_vs_legal | − | pressure without inventing illegal geometry as forced wins |
| d1_no_hypothetical_pass | − | semantics state pass not used |

Independent Stockfish used via skill pool during diagnostics.

---

## M. Actual live-agent comparison

Controlled toggle: **threat tool off** (Phase 6C-like) vs **on** (6D.1). Knowledge enabled on both.  
Artifacts: `live_agent_compare.json`, `live_agent_phase6c_no_threat_skill.jsonl`, `live_agent_phase6d1_with_threat_skill.jsonl`.

| Metric | Value |
|---|---|
| Cases | 10 threat-focused |
| `analyze_threats` used (6D.1) | **9 / 10** (skipped on `d1_safe_escape` — appropriate) |
| Mean latency 6C-like | ~26.0s |
| Mean latency 6D.1 | ~22.1s |

Representative behavior:

- **Hanging bishop / mate / recapture:** both arms often reach the right chess conclusion; 6D.1 routes through `analyze_threats` for structured severity/defense evidence.
- **Start position:** 6D.1 called Threat Analysis and reported no concrete hanging threat; 6C used `inspect_relationships` only.
- **Safe escape:** 6D.1 did **not** force the skill — negative control for over-invocation.
- **Quiet tactical / hypothetical-pass questions:** skill invoked; answers still hedged where defenses exist.

**Do not claim coaching quality win from invocation alone.** Both configurations frequently identified correct mechanisms; the skill adds inspectable threat evidence the prior path lacked.

Blind UI packets can be built from preserved answers later; **no human scores were manufactured**.

---

## N. Computational overhead

Skill diagnostics: avg ~1.67 engine calls/case under skill budget (some cases use more within max 8).  
Live: latency comparable or slightly lower on average in this sample (high variance; quiet-tactical remains expensive due to many explore/review calls). Cost fields reported `0.0` in this environment’s usage accounting — treat as incomplete metering, not “free.”

---

## O. Remaining limitations and unresolved capabilities

- No full SEE; loose-piece heuristic is count-based.
- Defense coverage is bounded; unexamined replies remain possible.
- Quiet long-horizon tactics beyond candidate generators may be missed unless engine-seeded or supplied.
- Opponent “threat if I pass” remains unresolved by design (no illegal pass).
- Threat search provenance is budget-level, not per-search ReviewMove IDs.
- **Outstanding earlier evaluation work:** Phase 6C did **not** complete a full controlled live Phase 6A/6B/6C comparison. Historical System C corpus is **not** a substitute. Documented as experimental limitation; not blocking 6D.1.

---

## P. Recommended Phase 6D.2 scope

Reuse Threat Analysis primitives for **Tactical Mechanism Analysis**:

- Restricted mobility / trapped pieces (beyond hanging)
- Pin exploitation chains
- Overloaded defenders
- Clearance / deflection
- Forks / discoveries
- Causal “why this wins” explanations grounded in examined defenses

Defer full Strategic Reasoning (structure, space, plans) to 6D.3. Avoid hardcoding Threat Analysis so opening/endgame/game-review skills can share candidate investigation + defense sampling.

---

## Q. Changed files, branch and commit

**Branch:** `jitarth/phase6d1-threat-analysis-skill`

Primary changes:

- `services/chess-engine/chess_service/skills/threat_analysis.py` (+ handler, app route, budgets, tests)
- `packages/analysis-schema/openapi.yaml` + example `31-analyze-threats-hanging.json` + mock + types
- `services/coach/coach/{tools,chess_client,prompts,investigation,config,agent,verification}.py`
- Coach/material/threat tests
- `eval/framework/experiments/phase6d1/*`
- `eval/reports/phase6d1_threat_analysis_skill.md`

---

## Representative traces (pointers)

| Outcome | Where |
|---|---|
| Successful hanging/mate investigations | `skill_diagnostic_results.json`; live 6D.1 rows for `d1_immediate_material`, `d1_mating_threat` |
| False-positive avoidance (start / recapture) | skill + live `d1_no_concrete_threat`, `d1_recapture_invalidates` |
| Unresolved / bounded opponent pressure | `d1_no_hypothetical_pass` semantics; live answers hedge “if you do nothing” |
| Skill unnecessary | live `d1_safe_escape` (`used_analyze_threats: false`) |

---

*Phase 6D.1 expands the agent’s ability to investigate threats with Core+Stockfish evidence while preserving Knowledge toggles, ReviewMove licenses, and Phase 6A material verification.*

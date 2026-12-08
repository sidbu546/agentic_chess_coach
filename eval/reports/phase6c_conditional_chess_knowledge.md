# Phase 6C — Conditional Chess Knowledge and Hypothesis Generation

**Branch:** `jitarth/phase6c-conditional-chess-knowledge`  
**Base:** Phase 6B `abedcc8`  
**Constraint:** No FINAL_TEST learning; no Phase 6D skills; no vector DB; no extra agents; no weight updates.

---

## A. Phase 6B behavioral validation

### A.1 Integration audit (what is mechanical vs advisory)

| Mechanism | Behavior | Enforcement |
|---|---|---|
| `inspect_relationships` | Lists Core facts (pin/hanging/check/xray/files); optional hypothesis audit record | **Mechanical** tool |
| Hypothesis records | Status + evidence refs in `InvestigationState` | **Mechanical** audit metadata (not player truth) |
| `review_move` cache | Reuse by UCI within request | **Mechanical** |
| Cache identity | Position fixed per request; keyed by reviewed UCI/SAN — **does not** include depth/multipv variants (budgets are settings-wide) | Partial |
| Sufficiency hints | Attached to review_move results | **Advisory** text |
| Teaching / license policy | System prompt blocks | **Advisory** (LLM) |
| Relationship digest in context | Injected from `/v1/position` facts | **Mechanical** injection; use is advisory |

Phase 6B validation before this phase was primarily unit/integration correctness. This phase adds locked diagnostic cases, deterministic retrieval probes, and live-agent on/off runs.

### A.2 Locked diagnostic set

Cases locked in `eval/framework/experiments/phase6c/diagnostic_case_selection.json` **before** inspecting Phase 6C answers (12 cases: DEV pin/hanging/clearance/equal/contrast/mate + fresh hanging, irrelevant-relationship, open-file, mobility-not-trapped, equal capture, quiet gradual).

Resolved FENs: `diagnostic_cases_resolved.json`.

### A.3 Corpus System C baseline (DEV; historical traces)

For overlapping DEV IDs, frozen System C traces (pre-6C) typically used `analyze_position` / `review_move` / `explore_line` without `inspect_relationships` or knowledge cards. Ideal Reasoning and qualitative notes remain evaluation-only references — **not** production knowledge sources.

---

## B. Knowledge architecture and design rationale

Knowledge is a **small conditional registry** that maps:

position facts + question cues → advisory principles → suggested hypotheses / procedures.

It does **not** replace Core, Stockfish, or verification. It improves activation of relevant investigation ideas the model may already “know” in weights but fail to apply reliably.

Smallest integration: deterministic `retrieve_knowledge` into the existing user context (+ optional `consult_knowledge` tool). No new orchestration framework.

---

## C. Knowledge record schema

`services/coach/coach/knowledge/schema.py` — `knowledge_record_v1`

Fields (optional per record): id, concept, category, description, applicable_fact_kinds, question_tags, suggested_hypotheses, candidate_guidance, required_facts, suggested_procedures, opponent_resources, evidence_requirements, disconfirming_evidence, exceptions, teaching_guidance, provenance, validation_status, version.

Every record states it is a **conditional investigation opportunity**, not an unconditional conclusion.

---

## D. Initial knowledge library and provenance

`services/coach/coach/knowledge/library_v1.json` — **15** records (K001–K015).

| ID | Concept | Provenance class |
|---|---|---|
| K001 | Hanging piece | General + DEV support |
| K002 | Pressure on pin | General + DEV L004/L005 |
| K003 | Clearance | General + DEV Rh8 |
| K004 | Forcing checks/captures first | General |
| K005 | Equal-capture practical tradeoffs | General + DEV L001 |
| K006 | Open/semi-open files | General |
| K007 | X-ray / battery | General |
| K008 | Checks / king safety | General |
| K009 | Defensive overload (capability-limited) | General; notes missing Core fact |
| K010 | Local not universal lessons | DEV L007 teaching |
| K011 | Opponent reply quality | DEV L006 investigation |
| K012 | Development vs greed | General opening principle |
| K013 | Irrelevant relationship (negative control) | Methodology |
| K014 | Restricted mobility ≠ trapped | Methodology; capability gap |
| K015 | Material after sequence | Verification / L003 |

**Not converted wholesale from L001–L007:** L002/L003 stay teaching/verification; L005 remains an explanatory pattern (prompt) with pin cards supporting investigation; FINAL_TEST Ideal text unused (`not_from_final_test: true` on all records).

---

## E. Retrieval and applicability mechanism

`retrieve_knowledge(facts, question, limit, enabled)`:

- Scores fact overlaps + question tags.
- Hard-requires facts when listed (with tag soft-fallback).
- **Methodology / negative-control cards activate only on explicit question tags** (never fact overlap alone).
- Default limit 4 (`COACH_KNOWLEDGE_LIMIT`); max 6.
- Configurable disable: `COACH_KNOWLEDGE=0`.

Injected into context via `format_retrieval_block`; optional `consult_knowledge` tool for a second look.

Retrieval is **advisory**. Ignored IDs beyond the limit are recorded when `consult_knowledge` runs.

---

## F. Integration with hypothesis generation and investigation

Intended loop (conceptual, not rigid):

1. Position + question  
2. Core facts in context  
3. Retrieve ≤N principles  
4. LLM proposes hypotheses (optionally knowledge-motivated)  
5. Existing tools investigate  
6. Hypothesis audit statuses updated (relationships → `supporting_observations` only)  
7. Verify claims; teach only supported conclusions  

Engine-guided and relationship-guided paths remain LLM-controlled. Knowledge is **not** required before Stockfish.

---

## G. Hypothesis outcome semantics

Statuses: `proposed` | `investigation_pending` | `supporting_observations` | `contradictory_observations` | `supported_in_scope` | `refuted` | `unresolved`.

**Mechanical rule encoded:** `inspect_relationships` never sets `supported_in_scope` — only `supporting_observations` or `unresolved`.

Supported conclusions for the player still require ordinary claim verification / tool evidence. Engine BEST ≠ mechanism supported.

---

## H. Positive and negative controls (tests)

`services/coach/tests/test_knowledge_phase6c.py`:

- Pin question + pin fact → K002  
- Equal-compare question → K005  
- Missing required facts rejected  
- K013/K014 suppressed without explicit cues  
- “trapped?” surfaces K014  
- Disabled retrieval empty  
- Bounded limit  
- `consult_knowledge` tool + context injection  
- Hypothesis not supported from relationships alone  

Coach suite: **99 passed**.

---

## I. Actual Phase 6A / 6B / 6C comparison

### I.1 Deterministic retrieval probe (all 12 cases)

Artifact: `knowledge_retrieval_probe.json`  
All 12 cases produced nonempty retrieval when enabled; empty when disabled.

Example: `dev_pin_ne5` facts `{pin, xray, semi_open_file}` → top hit **K002_pressure_on_pin** (score 8.1).

### I.2 Live-agent subset (Stockfish 17.1 + production LLM)

Six cases × knowledge **on** vs **off** under Phase 6C code  
(`live_agent_probe.json`, jsonl traces, `comparison_6c_on_vs_off.json`).

| Config | avg latency | avg LLM calls | avg tools | inspect_relationships rate |
|---|---|---|---|---|
| Knowledge **on** | 36.2s | 5.7 | 7.0 | 0.50 |
| Knowledge **off** | 32.8s | 5.7 | 7.5 | 0.83 |

All recorded claim verdicts **supported** in both configs (no CE manufactured).

**Observed behaviors (traces, not internal CoT):**

| Case | Knowledge on | Knowledge off | Notes |
|---|---|---|---|
| `dev_pin_ne5` | Names absolute pin; Ne5; contrasts Bxc6+ | Also names pin; different illustrative line | Both correct mechanism family; on used inspect_relationships |
| `dev_hanging_fork_qg1` | Qg1+ attacks undefended Bg2 | Same idea | On said “two pawns ahead” after bishop win — **material-language escape** remains (wording ≠ “N pawns up” postcheck) |
| `dev_clearance_rh8` | Rh8+ then Rxa8; piece language OK | Same | Clearance idea present both ways |
| `dev_equal_qc6_cxd5` | Practical complexity tradeoff; still prefers Qc6 | Similar | K005 retrieved; still not Ideal’s cxd5 preference — teaching preference ≠ engine |
| `fresh_hanging_bishop` | axb4 takes undefended bishop | Same | Positive hanging control |
| `fresh_limited_mobility_not_trapped` | Correctly **not** trapped; Nxe3 | Correctly not trapped | Negative control passed both ways |

**Phase 6A/6B historical (corpus System C):** DEV answers often correct on move choice but weaker on relationship-first teaching; no knowledge cards; no `inspect_relationships`.

**Interpretation:** Under current Phase 6B+6C prompts, knowledge **on** vs **off** did **not** produce a large automatic quality gap on this 6-case live slice — both often reached the right mechanism. Knowledge reliably **surfaces the right investigation cards** in context (pin/hanging/equal). Gains appear as activation/reliability aids, not magic. Cost: ~+3.5s average latency on this slice; no extra mandatory LLM call from retrieval itself (context injection only).

Keyword mentions ≠ reasoning proof; we rely on tool traces + answer substance above.

Blind human EG/PV ratings: **not collected** in this task (answers preserved for optional existing UI review).

---

## J. Computational overhead

| Item | Cost |
|---|---|
| Retrieval | In-process JSON score; negligible CPU |
| Context tokens | ~0.5–2KB advisory cards when hits exist |
| Extra LLM calls | **0** mandatory; `consult_knowledge` optional |
| Stockfish budgets | Unchanged |
| Live on vs off | Similar LLM call counts; on slightly slower wall time here |

---

## K. Remaining architectural limitations

1. Advisory knowledge can still be ignored or over-applied by the LLM.  
2. `review_move` still often called once per candidate (expected) and sometimes redundant with analyze.  
3. Material metaphor postcheck still misses some phrasings (“two pawns ahead”).  
4. No trapped-piece / overload Core detectors (explicitly deferred).  
5. Hypothesis `supported_in_scope` is rarely set automatically — by design — leaving most mechanism support in ordinary claims.  
6. Equal-move teaching preference (cxd5 vs Qc6) remains policy/player-model territory.

---

## L. Missing analytical capabilities

| Gap | Type | Notes |
|---|---|---|
| Trapped piece | Analytical capability | K014 documents; need dedicated analysis |
| Overload detector | Analytical / Core | K009 capability-limited |
| Threat enumeration | Skill | Compose attacks + search |
| Pawn-structure diff summaries | Core/skill | Help equal-capture teaching |
| Opening/endgame packs | Product skills | Out of 6C scope |

---

## M. Proposed Phase 6D scope

Do **not** implement here. Recommended first skills (compose primitives; few skills):

1. **Threat / forcing analysis** — questions: “what’s the threat?”, concrete CONCRETE anchors; compose checks/captures + short search; Policy invokes after BEST/MEANINGFULLY_WORSE.  
2. **Restricted mobility / trapped-piece analysis** — enumerate escapes + verify material loss; Knowledge K014 becomes actionable.  
3. **Tactical mechanism pack** — pin-pressure / hanging / clearance playbooks returning structured evidence objects.  
4. **Strategic / structure snapshot** (later) — doubled pawns, file occupation value; for equal-capture teaching.

Each should return structured evidence Policy can cite; overhead budgets must be explicit; validate with negative controls.

---

## N. Changed files, branch and commit

**Branch:** `jitarth/phase6c-conditional-chess-knowledge`

Primary additions:
- `services/coach/coach/knowledge/` (schema, library_v1.json, retrieve, __init__)
- `services/coach/coach/{agent,tools,config,investigation,prompts}.py` integration
- `services/coach/tests/test_knowledge_phase6c.py`
- `eval/framework/experiments/phase6c/*` diagnostics & live traces
- `eval/reports/phase6c_conditional_chess_knowledge.md`

### Representative actual traces

- **Improved activation:** `dev_pin_ne5` retrieval ranks K002; live answers explicitly teach the absolute pin (on and off under 6C prompts; corpus C historically weaker on relationship-first).  
- **Failed to uniquely improve:** equal-move Ideal preference (cxd5) still not adopted — knowledge does not override engine taste / L001 player preference.  
- **Worsened / residual:** hanging-fork answer with knowledge on used “two pawns ahead” after winning a bishop — verification gap, not fixed by knowledge cards.

---

*Phase 6C delivers a bounded conditional Knowledge layer with measured live diagnostics. Next: Phase 6D specialized analytical procedures where capability gaps are confirmed.*

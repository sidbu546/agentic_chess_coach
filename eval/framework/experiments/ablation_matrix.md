# Proposed official baseline and ablation experiment matrix

**Protocol:** v1.0  
**Status:** designed — **do not execute** confirmatory FINAL_TEST until approved  
**Stop line:** Stage 5 ends at plan + DEV pilot; no official holdout runs yet

---

## 1. Baselines (incremental addition)

| Exp | Comparison | Hypothesis | Primary metric | Guardrails | Dataset role |
|---|---|---|---|---|---|
| E1 | A → B | H_engine_tools | CC | — | FINAL_TEST (fresh) or VALIDATION first |
| E2 | B → C | H_review_move_licenses | unsupported_claim_rate / EG | S1 recall; cost | HISTORICAL already reported; reconfirm only on fresh FINAL_TEST |
| E3 | C → D | H_orchestration | redundant_tool_call_rate | CC, EG | Future |
| E4 | D → E | H_specialized_skills | concept_recall | factual_precision | Future |

Declare exact changed flags in each run manifest.

---

## 2. Evidence-layer controlled study (designed, not prematurely executed)

Goal: separate bundled C components.

| Arm | Config |
|---|---|
| B0 | Original System B |
| B1 | B + grounding-oriented prompt improvements using existing tools only |
| C_min | B + `review_move` with **minimal neutral** consumption instructions |
| C_full | Full System C (structured evidence + license guidance) |

Assess affordability before running: each arm × ~40–60 FINAL_TEST cases × Luna cost. Prefer DEV pilot subset first.

**Do not claim historical B/C isolates prompt vs skill.**

---

## 3. Full-system ablations (future, when components exist)

Offline configs only:

- Without structured evidence guidance  
- Without specialized skill orchestration  
- Without strategic principle library  
- Without optimized routing  
- Without feedback-derived updates  
- Without user-specific adaptation  

Never casually disable essential correctness infrastructure in production.

---

## 4. Decision rules (prospective)

For H_review_move_licenses (example — set numbers before official run):

- Accept if: EG mean paired Δ ≥ TBD **and** S1 recall not worse than B by > TBD **and** critical-error rate not worse  
- Cost: report $/answer and latency; accept only with explicit trade-off note  
- Do **not** require PV/PLA wins

---

## 5. What not to rerun

- Full historical B/C automatic TEST already reported — preserve; do not overwrite  
- Do not unblind historical packets casually  
- DEV pilot uses frozen answers only (no new inference required for usability check)

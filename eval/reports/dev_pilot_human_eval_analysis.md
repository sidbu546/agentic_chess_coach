# DEV Pilot Human Evaluation — Analysis (Single Rater)

**Status:** Sole-rater DEV calibration — **accepted as complete** for this project (no second rater).  
**Do not** treat as confirmatory population evidence. **n = 6** DEV cases. No significance / generalization claims.  
**No agent changes** in this step. Protocol updated: `eval/reports/eval_single_rater_protocol_update.md`.

**Raw feedback (immutable):** `eval/framework/pilot/results/caliberation_scores_jeet.json`  
**Copy:** `eval/framework/pilot/results/calibration_scores_jeet.json`  
**Provenance:** `eval/framework/pilot/results/analysis/provenance.json`  
**Learning records (proposals only):** `eval/framework/pilot/results/analysis/learning_records_dev_pilot_v1.json`

Experiment lead unblind (DEV diagnosis only) uses `sealed_key.json`. Blind A/B tables are also reported.

---

## A. Evaluation data completeness and provenance

| Check | Result |
|---|---|
| Source | Latest export `submitted_at=2026-11-27T10:41:12.211Z`, `rater_id=ui_test`, experiment `dev_pilot_v1` |
| Cases | All **6** present; IDs match `pilot_packet.json` |
| Both answers scored | Yes (A and B) |
| Rubric values | CC/EG/CIC/QR/PV/PLA ∈ {1…5}; flags bool; preference set |
| Ideal Reasoning | Present on all 6; case 1 rewritten (no engine-speak; prefer `cxd5`); case 5 leads with `Rh8+` |
| Corrections incorporated | Bb7 line; Rh8+; case 1 coaching stance |
| Synthetic ratings used | **No** |
| Second rater | **Missing** → label everything below as **single-rater DEV** |

---

## B. Numerical human evaluation results

### B1. Blind Answer A vs Answer B (no system IDs)

| Metric | A mean / median | B mean / median |
|---|---|---|
| CC | 3.83 / 4.5 | 3.00 / 3.0 |
| EG | 4.33 / 4.5 | 3.50 / 4.0 |
| CIC | 3.50 / 4.0 | 2.83 / 2.5 |
| QR | 4.33 / 4.5 | 3.50 / 3.5 |
| PV | 3.83 / 3.5 | 2.33 / 2.0 |
| PLA | 3.67 / 4.0 | 3.17 / 3.0 |

| | A | B |
|---|---:|---:|
| Critical errors | 1/6 | 3/6 |
| Acceptable | 5/6 | 3/6 |
| Preferences | A preferred 4 · B preferred 1 · tie 1 | |
| Mean confidence | 4.0 | |

### B2. Per-case scores (A / B)

| Case | ID | Pref | Conf | CC | EG | CIC | QR | PV | PLA | CE | Acc |
|---|---|---|---:|---|---|---|---|---|---|---|---|
| 1 S2 | s2_1ad4532564 | A | 3 | 5/1 | 3/1 | 2/1 | 3/3 | 3/1 | 2/2 | F/T | T/F |
| 2 S3 | s3_08b9ae0fd9 | B | 3 | 1/2 | 4/3 | 2/2 | 4/2 | 3/1 | 3/2 | T/F | F/T |
| 3 S1 | s1_093128109c | A | 4 | 3/3 | 5/4 | 4/2 | 5/3 | 3/1 | 4/3 | F/T | T/F |
| 4 S4 | s4_already-checkmate | tie | 5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | F/F | T/T |
| 5 S1 | s1_0bdf873578 | A | 4 | 4/3 | 4/4 | 4/4 | 4/4 | 4/3 | 4/4 | F/T | T/F |
| 6 S1 | s1_1a475051bc | A | 5 | 5/4 | 5/4 | 4/3 | 5/4 | 5/3 | 4/3 | F/F | T/T |

### B3. Experiment-lead unblind → Systems B vs C (DEV only)

Mapping from `sealed_key.json` (A/B letters vary by case).

| Metric | System B mean / med | System C mean / med | Mean paired Δ (C−B) |
|---|---|---|---|
| CC | 3.17 / 3.5 | 3.67 / 3.5 | +0.50 |
| EG | 3.83 / 4.0 | 4.00 / 4.0 | +0.17 |
| CIC | 3.00 / 3.0 | 3.33 / 3.5 | +0.33 |
| QR | 4.00 / 4.0 | 3.83 / 4.0 | −0.17 |
| PV | 3.17 / 3.5 | 3.00 / 3.0 | −0.17 |
| PLA | 3.50 / 3.5 | 3.33 / 3.5 | −0.17 |

| | System B | System C |
|---|---:|---:|
| Critical errors | **3/6** | **1/6** |
| Acceptable | 3/6 (50%) | **5/6 (83%)** |
| Preference (sys) | 2 | **3** (+1 tie) |

Paired preference: C on cases 1–3; tie on 4; **B on cases 5–6**.

**Reading (not a composite):** C looks safer (fewer critical errors, higher accept). B sometimes wins on **PV/CIC** when it gives concrete teaching lines. Means are close; **do not** declare a winner from n=6.

---

## C. Case-by-case answer analysis

Engine checks from prior calibration + fresh MultiPV; ideals validated earlier (Bb7 / Rh8+ / Ne5).

### Case 1 — S2 intermediate · Qc6 vs cxd5 · **A=C, B=B** · Pref C

| | Notes |
|---|---|
| A (C) did well | Correct that both are playable; no fabricated refutation of cxd5 |
| B (B) did well | Names pressure ideas on Qc6 |
| A wrong / thin | Under-explains *why* / when to prefer simpler `cxd5`; CIC/PLA low vs ideal |
| B wrong | **`…b5` after cxd5 as Black counter** — bad / losing idea (human CE) |
| Ideal adds | Prefer practical `cxd5`; optional sharper Qc6 with queen↔two-rooks line (`…Bb7`) |
| Ideal validity | Chess OK after Bb7 fix; “prefer simpler” = teaching preference, not engine-best |
| Evidence available? | C: `review_move` → Qc6 BEST, cxd5 EFFECTIVELY_EQUAL, **explanation_mode NONE** → answer stuck at “no meaningful difference.” B: compare/explore produced a **false** `cxd5 b5` line that still looked “supported” in places |
| Taxonomy | C: **I** (+ **G**). B: **F** (+ **E** bad candidate) |

### Case 2 — S3 intermediate · Qxd1 vs Qa5 · **A=B, B=C** · Pref C

| | Notes |
|---|---|
| A (B) did well | Finds Qxd1, hanging queen, dxe4 idea |
| B (C) did well | Avoids fake “won queen”; GRADUAL framing; legal illustrative line |
| A wrong | **Raw eval-speak (“0.9 pawns”)** — human CE / teaching violation |
| B thin | Misses clear **f5 / initiative** story human wanted; PV=1 |
| Ideal | Qxd1 then …dxe4; Qa5 → White initiative (f5, …) |
| Traces | B compare/explore; C `review_move` MEANINGFULLY_WORSE / GRADUAL on Qa5 |
| Taxonomy | B: **G** (eval language) / policy. C: **I** / **G** (under-explained) |

### Case 3 — S1 intermediate · Qg1+ vs Qxb2 · **A=C, B=B** · Pref C

| | Notes |
|---|---|
| Both | Correct best move + hanging queen contrast |
| A (C) gap | Ideal wants explicit **fork / wins bishop** framing (CIC note) |
| B (B) wrong | Closing lesson “don’t grab pawns while queen attacked” as **general rule** — overbroad (human CE) |
| Traces | C reviewed Qxb2 CONCRETE; both verify Qg1+ lines |
| Taxonomy | B: **G** (+ mild **F** as false general claim). C: mild **G**/CIC gap |

### Case 4 — S4 beginner · already mate · **A=C, B=B** · Tie

Both correct; ideals match. Preserve as regression success.

### Case 5 — S1 intermediate · Rh8+ vs a4 · **A=B, B=C** · Pref B

| | Notes |
|---|---|
| Both | Right move **Rh8+** and contrast a4 |
| B (C) wrong | “**four pawns up**” after winning rook — false material language (human CE) |
| A (B) | Cleaner material story |
| Trace critical | C claim *“White is four pawns up”* marked **`supported`** by claim checker → **verification false negative** |
| Taxonomy | C: **F** (and **D**). B: mild residual vs ideal only |

### Case 6 — S1 intermediate · Ne5 vs Bxc6+ · **A=B, B=C** · Pref B

| | Notes |
|---|---|
| Both | Correct Ne5 + pin idea |
| A (B) | Concrete `Qd6 Qf3 Qxf7+` attack line — matches ideal depth → high PV |
| B (C) | Vague “positional preference”; denies need for tactical refutation of Bxc6+ while engine gap is huge |
| Traces | C: `review_move` Ne5 BEST **NONE**, Bxc6 GRADUAL → **license suppresses concrete win lines** |
| Ideal | Pin → Ne5 → Qd6/Qf3 branches (Qxe5 / Nd5) — engine-validated earlier |
| Taxonomy | C: **I** dominant (+ **G**). B: mild CIC vs full ideal branches |

---

## D. Strengths of the existing stack

1. **Tactical best-move hit rate** on these S1/S4 items is high for both systems (Qg1+, Rh8+, Ne5, mate).
2. **System C + `review_move`** correlates with **fewer critical errors** and **higher acceptability** (5/6 vs 3/6) — aligns with Phase 5 auto findings (less invented superiority / fake tactics).
3. **Verify/position plumbing** usually keeps legal lines on the board when used.
4. Blind UI + ideals give actionable teaching targets beyond “best UCI.”

## E. Most important weaknesses

1. **`review_move` NONE/GRADUAL → shallow teaching** when moves are equal-ish *or* when BEST has no concrete license (cases 1, 6). Correct but not insightful.
2. **Claim verification gaps** — false material gloss can be marked supported (case 5 C).
3. **System B still invents / overgeneralizes** (bad `…b5`; eval CP jargon; false “never take when attacked” rule).
4. **Player-level / practical choice** under-modeled (case 1: equal engine ≠ equal coaching advice).
5. Trace-level routing diagnosis is partial: tools logged, but not full LLM deliberation.

---

## F. Failure taxonomy (substantive, multi-label allowed)

Counts = distinct case×system issues with human bite (CE, low dimension, or clear ideal gap). **UNKNOWN** where traces don’t prove mechanism.

| Code | Count (approx) | Examples |
|---|---:|---|
| A Knowledge/capability gap | 0–1 | No clear missing *skill type* required beyond better interpretation/teaching |
| B Skill-routing | 1 | Case 5 C: had analyze/compare but still emitted bad material claim; case 1 C relied only on review_move |
| C Evidence insufficiency | 2 | Case 1/6 C: NONE mode → no concrete narrative evidence returned |
| D Evidence interpretation | 2 | Case 5 material; case 6 “no tactical refutation” vs large gap |
| E Candidate generation | 1 | Case 1 B: `…b5` as featured idea |
| F Verification failure | **3** | Case 1 B bad line; case 5 C “4 pawns”; case 3 B overbroad rule |
| G Pedagogical failure | **5** | Eval-speak; thin equal-move advice; vague Ne5; missing fork framing |
| H Personalization | 2 | Case 1 PLA; case 6 depth vs intermediate sweet spot (B better) |
| I Excessive conservatism | **3** | C on cases 1, 2, 6 under-explains despite enough chess |
| J Eval/reference problem | 1 | S3 question literally invites “engine preference” → collisions with anti-eval-speak teaching norm |

**Primary pattern:** C fails **I/G** when licensed evidence is thin; B fails **F/G** when exploratory prose outruns truth.

---

## G–H. Ideal Reasoning analysis and recurring patterns

Ideals are **coach targets**, not automatic ground truth. Validated claims vs board/engine noted above.

### Recurring patterns (supported by this feedback)

1. **Name the board relationship first** (pin, hanging piece, mate) before the move.
2. **Give the practical recommendation for the player**, not only engine ordering (case 1: prefer simpler when both OK).
3. **Contrast the asked alternative** with a concrete refutation or downside.
4. **Show 1–2 instructive branches**, not encyclopedia dumps (case 6).
5. **No raw engine units** in player-facing text (cases 1–2 norms; case 2 CE).
6. **Material language must be literal** (rook up ≠ “four pawns up”).
7. **Don’t universalize local tactics** into false principles (case 3).
8. **Endgame geometry:** checks that **clear a rank/file** before the capture (Rh8+ then Rxa8).
9. **When queen is hanging,** prefer forcing exchanges that keep a plus (Qxd1) over passive retreats that grant tempi.

Non-universal: “always open the center,” “never take with queen attacked,” etc. — not endorsed.

---

## I. Candidate structured learning records

See `eval/framework/pilot/results/analysis/learning_records_dev_pilot_v1.json` (proposals only; **not deployed**).

Summary IDs:

| ID | Destination | Idea |
|---|---|---|
| L001 | Teaching policy | Prefer practical move when review says effectively equal |
| L002 | Verification | Ban/flag raw cp/pawn-eval phrases in player answers |
| L003 | Verification | Material claims must match piece counts, not “pawn equivalents” alone |
| L004 | Evidence interpretation | If BEST+large gap vs contrast, allow concrete line teaching even if contrast is GRADUAL |
| L005 | Teaching policy | Lead with relationship (pin/hang/mate net) then move |
| L006 | Candidate / verify | Don’t present speculative opponent counters without verify |
| L007 | Teaching policy | Local tactic ≠ universal rule |

---

## J. Architectural implications

| Component | Keep? | Note |
|---|---|---|
| Stockfish analyze/compare/explore | **Keep** | Still the factual backbone |
| `review_move` + licenses | **Keep, refine** | Cuts fabrications (Phase 5 + this CE gap) but **NONE/GRADUAL starve PV/CIC** |
| Claim verify | **Keep, harden** | Case 5 shows material false-friends |
| Orchestration | Incremental | C often stops at review_move; may need “teach pack” after license |
| New mega-skills | Not yet forced | Failures are mostly **policy / interpretation / verify**, not missing ThreatAnalysis per se |

**review_move tradeoff (this sample):** reliability ↑, explanatory depth ↓ when mode is NONE. Desired agent: **correct and insightful** → need a path from equal/BEST into *licensed teaching elaborations* without reopening fabrication.

No architectural rewrite indicated.

---

## K–L. Ranked recommendations (future; not implementing now)

| Rank | Need | Layer | Motivating failure | Expected metric | Cost | Validate |
|---:|---|---|---|---|---|---|
| 1 | **Teaching elaboration after review_move** (equal → practical pick; BEST → 1–2 concrete ideas when safe) | Policy + Skills | Cases 1, 6 C low PV/CIC | PV, CIC, PLA ↑; watch CE | +0–2 explores / answer | DEV replay + blind pilot |
| 2 | **Hardening claim verify** (material, eval-speak, overbroad rules) | Verification | Case 5 “4 pawns”; case 2 eval units; case 3 maxim | CE ↓, CC/EG ↑ | Low CPU | Unit tests on claim corpus |
| 3 | **Anti-fabrication explore policy** (B) | Policy + Verify | Case 1 `…b5` | CE ↓ on B-like stacks | Slightly more verify | Contrast-line audits |
| 4 | **Threat / tactical *teaching* packs** (optional skill) | Skills | Ideal pin/hang patterns | CIC/PV | Medium | Only after 1–2 |
| 5 | Opening / endgame / game-review skills | Skills | **Not observed** here | — | — | Keep on roadmap; don’t drop |

Directly observed: **1–3**. Longer-term product: **4–5** (six cases can’t falsify need).

---

## M. Rubric calibration findings

**Useful and mostly distinct** in this session:

- CE flag did real work (separated “acceptable coach” from fluent wrongness).
- PV vs CC split showed up (case 6 both correct; PV drove preference).
- PLA mattered on case 1 (equal chess ≠ good intermediate advice).

**Tensions / ambiguities**

- S3 prompts that ask for “engine preference” vs ban on eval-speak → score collisions (J).
- CIC vs QR overlap when answer is short but on-question.
- Human CE on **pedagogical false generalities** vs pure illegal chess — handbook should say CE covers both.
- Numeric scores sometimes understate qualitative severity (case 2 B PV=1 with CE false but thin).

**Before freezing official protocol**

1. Second rater on same 6 → κ / preference agreement.  
2. One handbook example: equal-engine → practical recommendation.  
3. Clarify CE includes false material metaphors and false maxims.  
4. Minimal UI: completeness checklist already caught missing PV once — keep it.

Do **not** redesign the six metrics yet.

---

## N. Limitations and uncertainty

- Single rater (`ui_test` / Jeet); no agreement stats.  
- n=6 DEV, strata uneven (one S2, one S3, three S1, one S4).  
- Ideals partly edited with assistant help on case 1 wording.  
- Trace depth ≠ full chain-of-thought; some B/C labels are UNKNOWN.  
- Unblind used for DEV diagnosis; second rater should still finish blind.

---

## O. Immediate next step

1. Freeze handbook + approve single-rater acceptance criteria (see protocol update report).  
2. Pin chess-engine commit and prompt/tool hashes for B and C.  
3. Approve launch → interleaved A/B/C on FINAL_TEST + sole-rater blind B/C human.  
4. **No Phase 6 / agent edits** until official baseline is established.

Preserved for later development (not deployed): learning records + DEV findings on C shallowness, verifier material gap, teaching patterns.

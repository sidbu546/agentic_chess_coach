# DEV calibration — single-rater workflow (protocol v1.0)

**Rubric:** `human_rubric_v1.0` (`annotation_handbook.md`)  
**Cases:** 6 frozen DEV pilot items (Systems B vs C answers, blinded)  
**Rater model:** **Sole human evaluator** for the current evaluation process  
**Status:** Calibration complete for Jeet (`caliberation_scores_jeet.json` / `calibration_scores_jeet.json`)

Do **not** start FINAL_TEST inference until acceptance criteria are approved and configs pinned (see `eval/reports/eval_official_v1_prep.md`).

Infrastructure still accepts multiple `rater=` IDs and optional agreement scripts; **a second rater is not required**.

---

## 0. Shared setup

```bash
# From repo root — regenerate packet if needed (python-chess)
services/chess-engine/.venv/bin/python eval/framework/pilot/run_dev_pilot.py

cd eval/framework/pilot/results
python3 -m http.server 8766
```

Or: `bash eval/framework/blind_ui/serve_pilot.sh` (chess service on `:8064`).

Sealed mapping: `sealed_key.json` — do not open while rating; experiment-lead unblind only after scores are locked.

---

## 1. Sole rater launch

```text
http://127.0.0.1:8766/rater.html?data=pilot_packet.json&rater=<your_id>
```

Use a stable `rater=` id (localStorage key). Example completed export: `rater=ui_test` saved as calibration scores under Jeet.

### Per case

1. Read question, level, board (+ neutral Stockfish aid).
2. Read Answer A and Answer B fully.
3. Score **CC, EG, CIC, QR, PV, PLA** (1–5 or N/A / Unable).
4. Set **critical error** and **acceptable** for each answer.
5. Set **preference**, **confidence**, reason when strong / major error.
6. Optional qualitative notes; **Ideal Reasoning** for gold coaching target.

### When finished

1. **Mark submitted** / **Export JSON**.
2. Save as:

```text
eval/framework/pilot/results/calibration_scores_<name>.json
```

3. Analysis (done for this pilot): `eval/reports/dev_pilot_human_eval_analysis.md`  
   Learning proposals (not deployed): `eval/framework/pilot/results/analysis/learning_records_dev_pilot_v1.json`

---

## 2. After sole-rater calibration (gate)

1. Confirm 6/6 complete; ideals/corrections locked.
2. Resolve remaining handbook ambiguities (single-rater judgment + mechanical complements).
3. Freeze rubric string (`human_rubric_v1.0` or bump if definitions change).
4. Approve acceptance criteria **before** any FINAL_TEST outputs.
5. **Stop for launch approval** — no Phase 6; no FINAL_TEST until approved.

Optional: `compare_calibration.py` remains available **if** a second export ever appears; it is **not** an approval gate.

---

## 3. Methodological limitation (required disclosure)

Sole-rater human scores reflect **one coach/developer’s judgments**. They are **not**:

- Independent multi-expert consensus  
- Population-level learner preferences  
- A substitute for Stockfish / claim verification on chess facts  

Always report complementary automatic metrics alongside human coaching-quality scores.

---

## 4. What not to do

- Do not require a second human rater for this project phase.
- Do not treat n=6 DEV as broad performance proof.
- Do not unblind during rating; do not edit frozen answers.
- Do not use calibration to edit System C before the official baseline run.
- Do not begin Phase 6 or FINAL_TEST until acceptance + pin checklist pass.

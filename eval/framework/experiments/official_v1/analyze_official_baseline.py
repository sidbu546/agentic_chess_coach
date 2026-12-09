#!/usr/bin/env python3
"""Unblind sole-rater FINAL_TEST human eval + aggregate official baseline results.

Does not modify production agent. FINAL_TEST feedback remains learning_eligible=false.
"""
from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
EVAL = ROOT / "eval"
OUT = EVAL / "framework" / "experiments" / "official_v1"
FT = EVAL / "dataset" / "final_test_v1"
BLIND = OUT / "blind_eval"
RAW = OUT / "raw"
ANALYSIS = OUT / "analysis"
FIGURES = OUT / "figures"
METRICS = OUT / "metrics"

RUBRIC = ["CC", "EG", "CIC", "QR", "PV", "PLA"]


def bootstrap_mean_ci(xs: list[float], n_boot: int = 5000, seed: int = 20261205) -> dict[str, float | None]:
    if not xs:
        return {"mean": None, "lo": None, "hi": None, "n": 0}
    rng = random.Random(seed)
    boots = []
    n = len(xs)
    for _ in range(n_boot):
        sample = [xs[rng.randrange(n)] for _ in range(n)]
        boots.append(mean(sample))
    boots.sort()
    lo = boots[int(0.025 * (n_boot - 1))]
    hi = boots[int(0.975 * (n_boot - 1))]
    return {"mean": mean(xs), "lo": lo, "hi": hi, "n": n, "median": median(xs)}


def dist(xs: list[float | int]) -> dict[str, int]:
    return dict(Counter(xs))


def load_json(path: Path) -> Any:
    return json.loads(path.read_text())


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def validate_human(scores: dict, packet: dict, sealed: dict) -> dict[str, Any]:
    score_ids = [it["id"] for it in scores["items"]]
    packet_ids = [it["id"] for it in packet["items"]]
    sealed_ids = [it["id"] for it in sealed["items"]]
    problems = []
    if scores.get("experiment_id") != "official_v1_final_test_bc24":
        problems.append("unexpected experiment_id")
    if scores.get("dataset_role") != "FINAL_TEST":
        problems.append("not FINAL_TEST")
    if scores.get("learning_eligible") is not False:
        problems.append("learning_eligible should be false")
    if not scores.get("submitted"):
        problems.append("not marked submitted")
    if set(score_ids) != set(packet_ids):
        problems.append("score ids != packet ids")
    if set(score_ids) != set(sealed_ids):
        problems.append("score ids != sealed ids")
    if scores.get("rater_id") != "jeet":
        problems.append("unexpected rater_id")
    # Completeness of ratings
    missing = []
    for it in scores["items"]:
        for side in ("A", "B"):
            sc = (it.get("scores") or {}).get(side) or {}
            for m in RUBRIC:
                v = sc.get(m)
                if not isinstance(v, (int, float)) or not (1 <= float(v) <= 5):
                    missing.append({"id": it["id"], "side": side, "metric": m, "value": v})
            if not isinstance(sc.get("critical_error"), bool):
                missing.append({"id": it["id"], "side": side, "metric": "critical_error", "value": sc.get("critical_error")})
            if not isinstance(sc.get("acceptable"), bool):
                missing.append({"id": it["id"], "side": side, "metric": "acceptable", "value": sc.get("acceptable")})
        if it.get("preference") not in ("A_preferred", "B_preferred", "tie", "unable_to_judge"):
            missing.append({"id": it["id"], "metric": "preference", "value": it.get("preference")})
    return {
        "ok": not problems and not missing,
        "problems": problems,
        "missing_or_invalid_fields": missing,
        "n_items": len(scores["items"]),
        "n_packet": len(packet["items"]),
        "n_planned_human_24": packet.get("human_subset_planned_n", 24),
        "excluded_from_packet": packet.get("excluded_from_packet") or [],
        "submitted": scores.get("submitted"),
        "submitted_at": scores.get("submitted_at"),
        "rater_id": scores.get("rater_id"),
        "experiment_id": scores.get("experiment_id"),
        "learning_eligible": scores.get("learning_eligible"),
        "synthetic_pilot_included": False,
        "note_23_vs_24": (
            "UI presented 23 of 24 prospectively selected human_eval cases because "
            "s4_ft_underpromotion-need had illegal start_fen (OPPOSITE_CHECK) so B/C "
            "answers could not be generated. Selection itself was pre-answer and unbiased; "
            "post-generation exclusion removes one S4 case → human S4 n=5 not 6."
        ),
    }


def unblind_rows(scores: dict, sealed: dict, cases_by_id: dict[str, dict]) -> list[dict[str, Any]]:
    key = {it["id"]: it for it in sealed["items"]}
    rows = []
    for it in scores["items"]:
        k = key[it["id"]]
        # Map blind letter -> system id
        letter_to_sys = {"A": k["A"], "B": k["B"]}
        sys_scores = {}
        for letter, sys_id in letter_to_sys.items():
            sys_scores[sys_id] = it["scores"][letter]
        pref = it.get("preference")
        if pref == "A_preferred":
            pref_sys = letter_to_sys["A"]
        elif pref == "B_preferred":
            pref_sys = letter_to_sys["B"]
        elif pref == "tie":
            pref_sys = "tie"
        else:
            pref_sys = "unable_to_judge"
        stratum = (cases_by_id.get(it["id"]) or {}).get("stratum")
        rows.append(
            {
                "id": it["id"],
                "index": it["index"],
                "stratum": stratum,
                "blind_map": letter_to_sys,
                "scores_by_system": sys_scores,
                "preference_blind": pref,
                "preference_system": pref_sys,
                "rater_confidence": it.get("rater_confidence"),
                "preference_reason": it.get("preference_reason"),
                "qualitative": {
                    letter_to_sys["A"]: ((it.get("qualitative") or {}).get("A") or {}).get("notes"),
                    letter_to_sys["B"]: ((it.get("qualitative") or {}).get("B") or {}).get("notes"),
                },
                "ideal_reasoning": it.get("ideal_reasoning"),
            }
        )
    return rows


def human_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"n_cases": len(rows), "systems": {}, "paired_deltas": {}, "preference": {}, "by_stratum": {}}
    for sys_id in ("B", "C"):
        sys: dict[str, Any] = {"metrics": {}, "critical_error": {}, "acceptable": {}}
        for m in RUBRIC:
            vals = [r["scores_by_system"][sys_id][m] for r in rows]
            sys["metrics"][m] = {
                "n": len(vals),
                "denominator": len(rows),
                "mean": mean(vals),
                "median": median(vals),
                "distribution": dist(vals),
                "bootstrap_95ci": bootstrap_mean_ci([float(v) for v in vals], seed=20261205 + hash(m + sys_id) % 1000),
            }
        ce = [1 if r["scores_by_system"][sys_id]["critical_error"] else 0 for r in rows]
        acc = [1 if r["scores_by_system"][sys_id]["acceptable"] else 0 for r in rows]
        sys["critical_error"] = {
            "n": len(ce),
            "count": sum(ce),
            "rate": sum(ce) / len(ce),
            "denominator": f"{sum(ce)}/{len(ce)}",
        }
        sys["acceptable"] = {
            "n": len(acc),
            "count": sum(acc),
            "rate": sum(acc) / len(acc),
            "denominator": f"{sum(acc)}/{len(acc)}",
        }
        out["systems"][sys_id] = sys

    for m in RUBRIC:
        deltas = [r["scores_by_system"]["C"][m] - r["scores_by_system"]["B"][m] for r in rows]
        out["paired_deltas"][m] = {
            "n_pairs": len(deltas),
            "mean_delta_C_minus_B": mean(deltas),
            "median_delta": median(deltas),
            "distribution_of_deltas": dist(deltas),
            "bootstrap_95ci_mean_delta": bootstrap_mean_ci([float(d) for d in deltas], seed=4242 + RUBRIC.index(m)),
            "case_deltas": [{"id": r["id"], "stratum": r["stratum"], "delta": r["scores_by_system"]["C"][m] - r["scores_by_system"]["B"][m]} for r in rows],
        }

    prefs = Counter(r["preference_system"] for r in rows)
    out["preference"] = {
        "n": len(rows),
        "B_wins": prefs.get("B", 0),
        "C_wins": prefs.get("C", 0),
        "ties": prefs.get("tie", 0),
        "unable": prefs.get("unable_to_judge", 0),
        "counts": dict(prefs),
        "note": "Pairwise preference is case-level; not independent of within-case metrics.",
    }
    confs = [r["rater_confidence"] for r in rows if isinstance(r.get("rater_confidence"), (int, float))]
    out["confidence"] = {
        "n": len(confs),
        "mean": mean(confs) if confs else None,
        "median": median(confs) if confs else None,
        "distribution": dist(confs),
    }

    # stratum breakdown
    by_s: dict[str, list] = defaultdict(list)
    for r in rows:
        by_s[r["stratum"] or "?"].append(r)
    for s, srows in sorted(by_s.items()):
        block = {"n": len(srows), "metrics": {}, "critical_error": {}, "preference": dict(Counter(r["preference_system"] for r in srows))}
        for sys_id in ("B", "C"):
            block["metrics"][sys_id] = {
                m: {
                    "mean": mean([r["scores_by_system"][sys_id][m] for r in srows]),
                    "n": len(srows),
                }
                for m in RUBRIC
            }
            block["critical_error"][sys_id] = {
                "rate": mean([1 if r["scores_by_system"][sys_id]["critical_error"] else 0 for r in srows]),
                "n": len(srows),
            }
        block["paired_delta_EG"] = mean(
            [r["scores_by_system"]["C"]["EG"] - r["scores_by_system"]["B"]["EG"] for r in srows]
        )
        out["by_stratum"][s] = block
    return out


def unsupported_causal_proxy(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Official human gate: S2∪S3 within human subset; EG<=2 or CE with causation notes.

    Without claim-level labels on all cases, primary automaticizable human signal is EG<=2
    and/or critical_error on S2/S3. Report both EG<=2 rate and CE rate; acceptance uses
    definition from frozen criteria.
    """
    s23 = [r for r in rows if r["stratum"] in ("S2", "S3")]
    out = {"n_s2_s3": len(s23), "systems": {}}
    for sys_id in ("B", "C"):
        eg_le2 = [r for r in s23 if r["scores_by_system"][sys_id]["EG"] <= 2]
        ce = [r for r in s23 if r["scores_by_system"][sys_id]["critical_error"]]
        # Primary operationalization used for gate: EG<=2 OR critical_error
        flagged = [r for r in s23 if r["scores_by_system"][sys_id]["EG"] <= 2 or r["scores_by_system"][sys_id]["critical_error"]]
        out["systems"][sys_id] = {
            "n": len(s23),
            "eg_le2_count": len(eg_le2),
            "eg_le2_rate": len(eg_le2) / max(1, len(s23)),
            "critical_error_count": len(ce),
            "critical_error_rate": len(ce) / max(1, len(s23)),
            "unsupported_proxy_count": len(flagged),
            "unsupported_proxy_rate": len(flagged) / max(1, len(s23)),
            "flagged_ids": [r["id"] for r in flagged],
            "definition": "EG<=2 OR critical_error on S2∪S3 human subset (proxy for unsupported causal / serious grounding failure)",
        }
    b = out["systems"]["B"]["unsupported_proxy_rate"]
    c = out["systems"]["C"]["unsupported_proxy_rate"]
    out["relative_reduction"] = None if b == 0 else (b - c) / b
    out["absolute_reduction"] = b - c
    return out


def auto_summary() -> dict[str, Any]:
    summary = load_json(METRICS / "summary.json")
    # Enrich with raw ops if needed
    enriched = {"dataset_version": "final_test_v1.0", "systems": {}, "exploratory_keyword": {}}
    for sid, block in summary["systems"].items():
        enriched["systems"][sid] = {
            "n_completed": block["n_completed"],
            "n_errors": block["n_errors"],
            "S1_refutation_recall": {
                "n": block["S1"]["n"],
                "rate": block["S1"]["refutation_recall"],
                "verified_line_first_recall": block["S1"].get("verified_line_first_recall"),
            },
            "claims": block["claims"],
            "ops": block["ops"],
            "engine": block["engine"],
            "tool_invocations": block["tool_invocations"],
            "review_move_usage": block.get("review_move_usage"),
            "fallbacks": block.get("fallbacks"),
        }
        enriched["exploratory_keyword"][sid] = {
            "S2_invented_clear_superiority_rate": block["S2"]["invented_clear_superiority_rate"],
            "S2_n": block["S2"]["n"],
            "S3_fabricates_tactic_keyword_rate": block["S3"]["fabricates_tactic_keyword_rate"],
            "S3_n": block["S3"]["n"],
            "label": "exploratory proxy only — not acceptance gate",
        }
    # Redundant investigation heuristic for C: review_move + compare/analyze same case
    c_rows = [load_json(p) for p in sorted((RAW / "c").glob("*.json"))]
    redundant = 0
    for r in c_rows:
        tools = r.get("tools_called") or []
        if "review_move" in tools and ("compare_moves" in tools or tools.count("analyze_position") >= 2):
            redundant += 1
    enriched["systems"]["C"]["redundant_investigation_heuristic"] = {
        "n_completed": sum(1 for r in c_rows if r.get("answer") and not r.get("error")),
        "count_review_move_plus_extra_compare_or_multi_analyze": redundant,
        "note": "Heuristic only; not proof of waste.",
    }
    # Expected-score loss / move legality: not available as dedicated scored fields → mark
    enriched["unavailable_metrics"] = [
        "expected_score_loss (not computed in official auto scorer)",
        "standalone move_legality rate (no dedicated legality scorer beyond coach verifier claims)",
    ]
    return enriched


def acceptance(human: dict, unsupported: dict, auto: dict) -> dict[str, Any]:
    eg = human["paired_deltas"]["EG"]
    eg_mean = eg["mean_delta_C_minus_B"]
    eg_ci = eg["bootstrap_95ci_mean_delta"]
    b_ce = human["systems"]["B"]["critical_error"]["rate"]
    c_ce = human["systems"]["C"]["critical_error"]["rate"]
    b_uns = unsupported["systems"]["B"]["unsupported_proxy_rate"]
    c_uns = unsupported["systems"]["C"]["unsupported_proxy_rate"]
    rel = unsupported["relative_reduction"]
    abs_red = unsupported["absolute_reduction"]
    if b_uns < 0.10:
        uns_pass = abs_red >= 0.05 or (b_uns == 0 and c_uns == 0)
        uns_rule = "near-zero baseline rule: absolute reduction >= 0.05 (or both zero)"
    else:
        uns_pass = (rel is not None and rel >= 0.30)
        uns_rule = "relative reduction >= 30%"

    s1b = auto["systems"]["B"]["S1_refutation_recall"]["rate"]
    s1c = auto["systems"]["C"]["S1_refutation_recall"]["rate"]
    lat_b = auto["systems"]["B"]["ops"]["total_ms"]["mean"]
    lat_c = auto["systems"]["C"]["ops"]["total_ms"]["mean"]
    cost_b = auto["systems"]["B"]["ops"]["tokens"]["cost_mean_usd"]
    cost_c = auto["systems"]["C"]["ops"]["tokens"]["cost_mean_usd"]

    def mat_det(metric: str) -> dict[str, Any]:
        d = human["paired_deltas"][metric]["mean_delta_C_minus_B"]
        return {
            "target": "no material deterioration: mean paired Δ (C−B) >= -0.30",
            "observed_mean_delta": d,
            "n": human["paired_deltas"][metric]["n_pairs"],
            "status": "PASS" if d >= -0.30 else "FAIL",
        }

    criteria = {
        "unsupported_causal_proxy_S2S3": {
            "target": ">=30% relative reduction C vs B (or near-zero absolute rule)",
            "rule_applied": uns_rule,
            "rate_B": b_uns,
            "rate_C": c_uns,
            "relative_reduction": rel,
            "absolute_reduction": abs_red,
            "n": unsupported["n_s2_s3"],
            "status": "PASS" if uns_pass else "FAIL",
            "limitation": "Operationalized as EG<=2 OR critical_error on S2∪S3; detailed claim labels not completed as separate gate.",
        },
        "EG_paired_gain": {
            "target": "mean paired EG Δ (C−B) >= +0.30",
            "observed": eg_mean,
            "bootstrap_95ci": eg_ci,
            "n": eg["n_pairs"],
            "status": "PASS" if eg_mean >= 0.30 else "FAIL",
            "limitation": "Single rater; n=23 pairs.",
        },
        "S1_refutation_recall_guardrail": {
            "target": "C recall >= B recall on S1 FINAL_TEST",
            "B": s1b,
            "C": s1c,
            "n": auto["systems"]["B"]["S1_refutation_recall"]["n"],
            "status": "PASS" if s1c >= s1b else "FAIL",
        },
        "critical_error_guardrail_human": {
            "target": "C CE rate <= B CE rate on human subset",
            "B": b_ce,
            "C": c_ce,
            "n": human["n_cases"],
            "status": "PASS" if c_ce <= b_ce else "FAIL",
        },
        "QR_no_material_deterioration": mat_det("QR"),
        "PV_no_material_deterioration": mat_det("PV"),
        "efficiency_latency": {
            "target": "mean latency C <= 1.20 × B",
            "B_ms": lat_b,
            "C_ms": lat_c,
            "ratio_C_over_B": lat_c / lat_b if lat_b else None,
            "status": "PASS" if lat_b and lat_c <= 1.20 * lat_b else "FAIL",
            "n_note": "ops include 60 file rows; 1 B/C error case near-zero ms",
        },
        "efficiency_cost": {
            "target": "mean cost C <= 1.20 × B",
            "B_usd": cost_b,
            "C_usd": cost_c,
            "ratio_C_over_B": cost_c / cost_b if cost_b else None,
            "status": "PASS" if cost_b and cost_c <= 1.20 * cost_b else "FAIL",
        },
    }
    hard = [
        criteria["unsupported_causal_proxy_S2S3"]["status"],
        criteria["EG_paired_gain"]["status"],
        criteria["S1_refutation_recall_guardrail"]["status"],
        criteria["critical_error_guardrail_human"]["status"],
        criteria["QR_no_material_deterioration"]["status"],
        criteria["PV_no_material_deterioration"]["status"],
        criteria["efficiency_latency"]["status"],
        criteria["efficiency_cost"]["status"],
    ]
    criteria["overall_engineering_accept_C_over_B"] = {
        "status": "PASS" if all(s == "PASS" for s in hard) else "FAIL",
        "note": "Engineering gate only; not statistical significance / expert consensus.",
    }
    return criteria


def failure_taxonomy(rows: list[dict[str, Any]], human: dict) -> dict[str, Any]:
    """Categorize from human CE/notes + known architectural issues. Confirmed vs hypothesis labeled."""
    cats = defaultdict(list)
    for r in rows:
        for sys_id in ("B", "C"):
            sc = r["scores_by_system"][sys_id]
            notes = (r.get("qualitative") or {}).get(sys_id) or ""
            if sc["critical_error"]:
                cats["critical_chess_or_grounding_error"].append({"id": r["id"], "system": sys_id, "notes": notes})
            if sc["EG"] <= 2:
                cats["evidence_interpretation_or_insufficient_grounding"].append({"id": r["id"], "system": sys_id})
            if sc["PV"] <= 2 and sc["EG"] >= 3:
                cats["excessive_conservatism_or_shallow_teaching"].append({"id": r["id"], "system": sys_id, "notes": notes})
            if sc["CIC"] <= 2:
                cats["chess_insight_gap"].append({"id": r["id"], "system": sys_id})
            if sc["PLA"] <= 2:
                cats["personalization_or_level_mismatch"].append({"id": r["id"], "system": sys_id})
            if sc["QR"] <= 2:
                cats["question_resolution_failure"].append({"id": r["id"], "system": sys_id})
            low = notes.lower()
            if "material" in low or "pawn" in low and "wrong" in low:
                cats["verification_or_material_language_hypothesis"].append({"id": r["id"], "system": sys_id, "notes": notes})
            if "lesson" in low and ("wrong" in low or "no need" in low):
                cats["pedagogical_takeaway_failure"].append({"id": r["id"], "system": sys_id, "notes": notes})

    # Known from DEV / architecture (hypothesis for Phase 6, not FINAL_TEST learning)
    known = [
        {
            "category": "verification_failures",
            "status": "confirmed_in_DEV_architecture",
            "detail": "Material-description verifier gap (false-supported material claims).",
            "phase6_source": "DEV",
        },
        {
            "category": "excessive_conservatism",
            "status": "hypothesis_supported_by_DEV_and_check_official_PV",
            "detail": "C safer but sometimes shallower teaching vs B.",
            "phase6_source": "DEV + official PV paired delta",
        },
        {
            "category": "evaluation_reference_problems",
            "status": "confirmed",
            "detail": "s4_ft_underpromotion-need illegal FEN excluded from human packet.",
            "phase6_source": "dataset",
        },
    ]
    summary = {
        "n_cases": len(rows),
        "categories": {
            k: {"count_mentions": len(v), "examples": v[:8], "note": "Counts are mention events (system×case), not independent samples."}
            for k, v in cats.items()
        },
        "architecture_known_issues": known,
        "isolation_warning": "FINAL_TEST qualitative/Ideal Reasoning must not become learning records.",
    }
    # Severity snapshot
    summary["severity"] = {
        "B_CE_rate": human["systems"]["B"]["critical_error"]["rate"],
        "C_CE_rate": human["systems"]["C"]["critical_error"]["rate"],
        "B_acceptable_rate": human["systems"]["B"]["acceptable"]["rate"],
        "C_acceptable_rate": human["systems"]["C"]["acceptable"]["rate"],
        "mean_PV_delta_C_minus_B": human["paired_deltas"]["PV"]["mean_delta_C_minus_B"],
        "mean_EG_delta_C_minus_B": human["paired_deltas"]["EG"]["mean_delta_C_minus_B"],
    }
    return summary


def write_figure_specs(human: dict, auto: dict, unsupported: dict) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    figs = {
        "figure_1_abc_s1_recall": {
            "title": "S1 tactical refutation recall (FINAL_TEST)",
            "type": "bar",
            "n": {"A": 15, "B": 15, "C": 15},
            "series": {
                "recall": [
                    auto["systems"]["A"]["S1_refutation_recall"]["rate"],
                    auto["systems"]["B"]["S1_refutation_recall"]["rate"],
                    auto["systems"]["C"]["S1_refutation_recall"]["rate"],
                ]
            },
            "categories": ["A", "B", "C"],
            "ylab": "Recall rate",
        },
        "figure_2_bc_human_means": {
            "title": "Human rubric means B vs C (n=23 pairs, sole rater)",
            "type": "grouped_bar",
            "metrics": RUBRIC,
            "B": [human["systems"]["B"]["metrics"][m]["mean"] for m in RUBRIC],
            "C": [human["systems"]["C"]["metrics"][m]["mean"] for m in RUBRIC],
            "ylab": "Mean score (1–5)",
        },
        "figure_3_paired_deltas": {
            "title": "Paired mean Δ (C−B) with bootstrap 95% CI",
            "type": "forest",
            "metrics": RUBRIC,
            "mean": [human["paired_deltas"][m]["mean_delta_C_minus_B"] for m in RUBRIC],
            "lo": [human["paired_deltas"][m]["bootstrap_95ci_mean_delta"]["lo"] for m in RUBRIC],
            "hi": [human["paired_deltas"][m]["bootstrap_95ci_mean_delta"]["hi"] for m in RUBRIC],
            "ylab": "Δ score",
        },
        "figure_4_ce_accept": {
            "title": "Critical error and acceptability rates (n=23)",
            "B_CE": human["systems"]["B"]["critical_error"]["rate"],
            "C_CE": human["systems"]["C"]["critical_error"]["rate"],
            "B_acc": human["systems"]["B"]["acceptable"]["rate"],
            "C_acc": human["systems"]["C"]["acceptable"]["rate"],
        },
        "figure_5_preference": {
            "title": "Blind preference after unblind (system wins)",
            "counts": human["preference"]["counts"],
        },
        "figure_6_cost_latency": {
            "title": "Mean latency and inference cost A/B/C",
            "latency_ms": [auto["systems"][s]["ops"]["total_ms"]["mean"] for s in ("A", "B", "C")],
            "cost_usd": [auto["systems"][s]["ops"]["tokens"]["cost_mean_usd"] for s in ("A", "B", "C")],
            "categories": ["A", "B", "C"],
        },
        "figure_7_quality_cost": {
            "title": "Quality vs cost (EG mean human subset vs mean $/answer)",
            "points": [
                {"system": "B", "EG": human["systems"]["B"]["metrics"]["EG"]["mean"], "cost": auto["systems"]["B"]["ops"]["tokens"]["cost_mean_usd"]},
                {"system": "C", "EG": human["systems"]["C"]["metrics"]["EG"]["mean"], "cost": auto["systems"]["C"]["ops"]["tokens"]["cost_mean_usd"]},
            ],
            "note": "Human EG only on n=23; cost on full FINAL_TEST ops.",
        },
        "figure_8_unsupported_proxy": {
            "title": "Unsupported-proxy rate on S2∪S3 human subset",
            "B": unsupported["systems"]["B"]["unsupported_proxy_rate"],
            "C": unsupported["systems"]["C"]["unsupported_proxy_rate"],
            "n": unsupported["n_s2_s3"],
            "definition": unsupported["systems"]["B"]["definition"],
        },
        "figure_9_stratum_EG": {
            "title": "Mean EG by stratum (B vs C)",
            "strata": sorted(human["by_stratum"].keys()),
            "B": [human["by_stratum"][s]["metrics"]["B"]["EG"]["mean"] for s in sorted(human["by_stratum"].keys())],
            "C": [human["by_stratum"][s]["metrics"]["C"]["EG"]["mean"] for s in sorted(human["by_stratum"].keys())],
            "n": [human["by_stratum"][s]["n"] for s in sorted(human["by_stratum"].keys())],
        },
    }
    write_json(FIGURES / "index.json", figs)
    # Also emit lightweight SVG bars for key figures
    def bar_svg(path: Path, title: str, labels: list[str], values: list[float], ylab: str, ymax: float | None = None):
        w, h = 640, 360
        pad = 60
        vmax = ymax if ymax is not None else max(values + [0.01])
        bw = (w - 2 * pad) / max(1, len(values))
        parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            f'<rect width="100%" height="100%" fill="white"/>',
            f'<text x="{w/2}" y="28" text-anchor="middle" font-family="Helvetica" font-size="16">{title}</text>',
            f'<text x="18" y="{h/2}" text-anchor="middle" font-family="Helvetica" font-size="12" transform="rotate(-90 18 {h/2})">{ylab}</text>',
        ]
        for i, (lab, val) in enumerate(zip(labels, values)):
            bh = (h - 2 * pad) * (val / vmax)
            x = pad + i * bw + bw * 0.15
            y = h - pad - bh
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw*0.7:.1f}" height="{bh:.1f}" fill="#334155"/>')
            parts.append(f'<text x="{x+bw*0.35:.1f}" y="{h-pad+18}" text-anchor="middle" font-family="Helvetica" font-size="12">{lab}</text>')
            parts.append(f'<text x="{x+bw*0.35:.1f}" y="{y-6:.1f}" text-anchor="middle" font-family="Helvetica" font-size="11">{val:.2f}</text>')
        parts.append("</svg>")
        path.write_text("\n".join(parts) + "\n")

    bar_svg(
        FIGURES / "fig1_s1_recall.svg",
        "S1 refutation recall (n=15)",
        ["A", "B", "C"],
        figs["figure_1_abc_s1_recall"]["series"]["recall"],
        "Recall",
        1.0,
    )
    bar_svg(
        FIGURES / "fig6_latency.svg",
        "Mean e2e latency (ms)",
        ["A", "B", "C"],
        figs["figure_6_cost_latency"]["latency_ms"],
        "ms",
    )
    bar_svg(
        FIGURES / "fig6_cost.svg",
        "Mean inference cost (USD/answer)",
        ["A", "B", "C"],
        figs["figure_6_cost_latency"]["cost_usd"],
        "USD",
    )


def freeze_manifest(validation: dict, human: dict, auto: dict, acceptance: dict) -> dict[str, Any]:
    pins = load_json(OUT / "pins_launch.json")
    completeness = load_json(OUT / "completeness.json")
    sel = load_json(FT / "human_subset_selection.json")
    scores_path = BLIND / "results" / "locked" / "blind_scores_jeet_official_v1_final_test_bc24.LOCKED.json"
    sha = None
    if (BLIND / "results" / "locked" / "LOCK_MANIFEST.json").exists():
        sha = load_json(BLIND / "results" / "locked" / "LOCK_MANIFEST.json").get("sha256")
    man = {
        "schema_version": "baseline_manifest_v1",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol_version": "1.0",
        "dataset_version": "final_test_v1.0",
        "dataset_role": "FINAL_TEST",
        "human_eval": {
            "planned_n": 24,
            "scored_n": 23,
            "excluded": validation["excluded_from_packet"],
            "rater": "jeet",
            "sole_rater": True,
            "scores_locked_path": str(scores_path.relative_to(ROOT)),
            "scores_sha256": sha,
            "sealed_key": "eval/framework/experiments/official_v1/blind_eval/sealed_key.json",
            "learning_eligible": False,
        },
        "human_subset_selection": sel["method"],
        "systems": {
            "A": load_json(OUT / "config_system_a.json"),
            "B": load_json(OUT / "config_system_b.json"),
            "C": load_json(OUT / "config_system_c.json"),
        },
        "pins": pins,
        "completeness": completeness,
        "metric_implementations": {
            "auto": "eval/framework/experiments/official_v1/score_final_test.py + eval/baseline/score_official_b.py",
            "human_unblind": "eval/framework/experiments/official_v1/analyze_official_baseline.py",
            "acceptance": "eval/framework/experiments/official_v1/acceptance_criteria.md",
        },
        "acceptance_overall": acceptance["overall_engineering_accept_C_over_B"],
        "confounds_and_limitations": [
            "Sole rater — no inter-rater agreement / expert consensus",
            "Human n=23 not 24 due to illegal FEN case exclusion",
            "Model alias vs resolved snapshot partially documented",
            "B→C bundles review_move + licenses (not isolated)",
            "Keyword S2/S3 exploratory only",
            "Verifier material-description gap intentionally unfixed in baseline systems",
            "Do not retune agent against this FINAL_TEST set",
        ],
        "immutability": "Official results must remain unchanged after Phase 6 begins.",
    }
    write_json(OUT / "baseline_manifest.json", man)
    return man


def main() -> None:
    ANALYSIS.mkdir(parents=True, exist_ok=True)
    scores = load_json(BLIND / "results" / "blind_scores_jeet_official_v1_final_test_bc24.json")
    packet = load_json(BLIND / "blind_packet.json")
    sealed = load_json(BLIND / "sealed_key.json")
    cases = [json.loads(l) for l in (FT / "cases.jsonl").read_text().splitlines() if l.strip()]
    cases_by_id = {c["id"]: c for c in cases}

    validation = validate_human(scores, packet, sealed)
    write_json(ANALYSIS / "human_validation.json", validation)
    if not validation["ok"]:
        raise SystemExit(f"human validation failed: {validation}")

    rows = unblind_rows(scores, sealed, cases_by_id)
    write_json(ANALYSIS / "human_unblinded_rows.json", {"n": len(rows), "rows": rows})

    human = human_summary(rows)
    write_json(ANALYSIS / "human_metrics.json", human)

    unsupported = unsupported_causal_proxy(rows)
    write_json(ANALYSIS / "unsupported_causal_proxy.json", unsupported)

    auto = auto_summary()
    write_json(ANALYSIS / "auto_metrics.json", auto)

    acc = acceptance(human, unsupported, auto)
    write_json(ANALYSIS / "acceptance_assessment.json", acc)

    fail = failure_taxonomy(rows, human)
    write_json(ANALYSIS / "failure_taxonomy.json", fail)

    write_figure_specs(human, auto, unsupported)
    man = freeze_manifest(validation, human, auto, acc)

    # Compact print
    print(json.dumps({
        "validation_ok": validation["ok"],
        "n_human": human["n_cases"],
        "EG_delta": human["paired_deltas"]["EG"]["mean_delta_C_minus_B"],
        "PV_delta": human["paired_deltas"]["PV"]["mean_delta_C_minus_B"],
        "CE": {"B": human["systems"]["B"]["critical_error"], "C": human["systems"]["C"]["critical_error"]},
        "preference": human["preference"],
        "unsupported": {k: unsupported["systems"][k]["unsupported_proxy_rate"] for k in ("B", "C")},
        "acceptance_overall": acc["overall_engineering_accept_C_over_B"],
        "S1": {s: auto["systems"][s]["S1_refutation_recall"]["rate"] for s in ("A", "B", "C")},
    }, indent=2))


if __name__ == "__main__":
    main()

"""Reproducible aggregation for protocol v1.0 human and preference metrics."""

from __future__ import annotations

from collections import Counter
from statistics import mean, median
from typing import Any, Iterable, Mapping, Sequence

METRIC_KEYS = ("CC", "EG", "CIC", "QR", "PV", "PLA")
SPECIAL = frozenset({"NOT_APPLICABLE", "UNABLE_TO_JUDGE"})


def _numeric(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        iv = int(value)
        if 1 <= iv <= 5:
            return iv
        return None
    if isinstance(value, str) and value in SPECIAL:
        return None
    return None


def _collect_metric(scores: Iterable[Mapping[str, Any]], key: str) -> dict[str, Any]:
    nums: list[int] = []
    missing = 0
    special = Counter()
    for s in scores:
        v = s.get(key)
        n = _numeric(v)
        if n is not None:
            nums.append(n)
        elif isinstance(v, str) and v in SPECIAL:
            special[v] += 1
            missing += 1
        else:
            missing += 1
    return {
        "n": len(nums),
        "missing_or_special": missing,
        "special_counts": dict(special),
        "mean": mean(nums) if nums else None,
        "median": median(nums) if nums else None,
        "distribution": dict(Counter(nums)),
    }


def aggregate_answer_quality(
    records: Sequence[Mapping[str, Any]],
    *,
    slot: str = "A",
) -> dict[str, Any]:
    """Aggregate six-metric answer quality for one blind slot across records.

    Denominator for mean/median: cases with a numeric score for that metric.
    Does not invent a composite score.
    """
    scores = []
    for r in records:
        block = (r.get("scores") or {}).get(slot) or {}
        scores.append(block)
    out = {k: _collect_metric(scores, k) for k in METRIC_KEYS}
    out["n_records"] = len(records)
    out["critical_error_rate"] = critical_error_rate(records, slot=slot)
    out["acceptable_rate"] = _bool_rate(records, slot=slot, field="acceptable")
    return out


def critical_error_rate(
    records: Sequence[Mapping[str, Any]],
    *,
    slot: str = "A",
) -> dict[str, Any]:
    flags: list[bool] = []
    for r in records:
        block = (r.get("scores") or {}).get(slot) or {}
        v = block.get("critical_error")
        if isinstance(v, bool):
            flags.append(v)
    return {
        "n": len(flags),
        "rate": (sum(flags) / len(flags)) if flags else None,
        "count": sum(flags) if flags else 0,
    }


def _bool_rate(
    records: Sequence[Mapping[str, Any]],
    *,
    slot: str,
    field: str,
) -> dict[str, Any]:
    flags: list[bool] = []
    for r in records:
        block = (r.get("scores") or {}).get(slot) or {}
        v = block.get(field)
        if isinstance(v, bool):
            flags.append(v)
    return {
        "n": len(flags),
        "rate": (sum(flags) / len(flags)) if flags else None,
    }


def paired_score_differences(
    records: Sequence[Mapping[str, Any]],
    *,
    metric: str,
    slot_x: str = "A",
    slot_y: str = "B",
) -> dict[str, Any]:
    """Case-level paired differences (X − Y) preserving pairing.

    Multiple ratings of the same case should be aggregated to case level
    before calling this if independence of chess cases is required.
    """
    diffs: list[float] = []
    for r in records:
        scores = r.get("scores") or {}
        x = _numeric((scores.get(slot_x) or {}).get(metric))
        y = _numeric((scores.get(slot_y) or {}).get(metric))
        if x is not None and y is not None:
            diffs.append(float(x - y))
    return {
        "metric": metric,
        "n_paired": len(diffs),
        "diffs": diffs,
        "mean_diff": mean(diffs) if diffs else None,
        "median_diff": median(diffs) if diffs else None,
    }


def preference_summary(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize pairwise preferences with explicit denominators."""
    counts = Counter()
    neither = 0
    for r in records:
        pref = r.get("preference")
        if pref in {"A_preferred", "B_preferred", "tie", "unable_to_judge"}:
            counts[pref] += 1
        scores = r.get("scores") or {}
        a_ok = (scores.get("A") or {}).get("acceptable")
        b_ok = (scores.get("B") or {}).get("acceptable")
        if a_ok is False and b_ok is False:
            neither += 1
    n = sum(counts.values())
    decisive = counts["A_preferred"] + counts["B_preferred"]
    return {
        "n": n,
        "counts": dict(counts),
        "neither_acceptable": neither,
        "decisive_win_rate_A": (
            counts["A_preferred"] / decisive if decisive else None
        ),
        "decisive_win_rate_B": (
            counts["B_preferred"] / decisive if decisive else None
        ),
        "tie_adjusted_A": (
            (counts["A_preferred"] + 0.5 * counts["tie"]) / n if n else None
        ),
        "tie_adjusted_B": (
            (counts["B_preferred"] + 0.5 * counts["tie"]) / n if n else None
        ),
    }

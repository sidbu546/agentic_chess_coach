"""Reusable figure data + optional matplotlib PNGs from recorded results.

Never fabricate experimental numbers. Empty inputs yield empty figure specs.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..stats.aggregate import METRIC_KEYS, aggregate_answer_quality, preference_summary


def dataset_composition(
    cases: Sequence[Mapping[str, Any]],
    *,
    dataset_version: str,
) -> dict[str, Any]:
    """Figure 1 — case counts by stratum and role/split."""
    by_stratum = Counter(c.get("stratum") or c.get("meta", {}).get("stratum") for c in cases)
    by_split = Counter(c.get("split") or c.get("role") for c in cases)
    return {
        "figure": 1,
        "title": "Dataset composition",
        "dataset_version": dataset_version,
        "n": len(cases),
        "by_stratum": dict(by_stratum),
        "by_split_or_role": dict(by_split),
        "higher_or_lower": "n/a (counts)",
        "units": "cases",
    }


def six_dim_quality(
    records: Sequence[Mapping[str, Any]],
    *,
    system_labels: Mapping[str, str],
    dataset_version: str,
    protocol_version: str = "1.0",
) -> dict[str, Any]:
    """Figure 3 — six-dimensional answer quality (slot A/B → system labels)."""
    agg_a = aggregate_answer_quality(records, slot="A")
    agg_b = aggregate_answer_quality(records, slot="B")
    series = {}
    for slot, agg in (("A", agg_a), ("B", agg_b)):
        label = system_labels.get(slot, slot)
        series[label] = {
            k: {"mean": agg[k]["mean"], "n": agg[k]["n"], "distribution": agg[k]["distribution"]}
            for k in METRIC_KEYS
        }
    return {
        "figure": 3,
        "title": "Six-dimensional answer quality",
        "dataset_version": dataset_version,
        "protocol_version": protocol_version,
        "sample_size_records": len(records),
        "metrics": list(METRIC_KEYS),
        "series": series,
        "higher_or_lower": "higher is better",
        "units": "mean ordinal score (1–5)",
        "note": "No validated composite; report metrics separately.",
    }


def preference_bars(
    records: Sequence[Mapping[str, Any]],
    *,
    system_labels: Mapping[str, str],
    dataset_version: str,
) -> dict[str, Any]:
    """Figure 5 — human preference."""
    summary = preference_summary(records)
    return {
        "figure": 5,
        "title": "Human preference",
        "dataset_version": dataset_version,
        "system_labels": dict(system_labels),
        "summary": summary,
        "higher_or_lower": "higher win share is better (with ties documented)",
        "units": "counts / rates",
    }


def efficiency_summary(
    runs: Sequence[Mapping[str, Any]],
    *,
    dataset_version: str,
) -> dict[str, Any]:
    """Figure 7 — agent efficiency (from recorded execution metrics)."""
    keys = [
        "llm_invocations_per_answer",
        "tool_calls_per_answer",
        "engine_searches_per_answer",
        "input_tokens",
        "output_tokens",
        "e2e_latency_s",
        "inference_cost_per_answer",
    ]
    by_system: dict[str, dict[str, list[float]]] = {}
    for r in runs:
        sid = str(r.get("system_id", "unknown"))
        bucket = by_system.setdefault(sid, {k: [] for k in keys})
        for k in keys:
            v = r.get(k)
            if isinstance(v, (int, float)):
                bucket[k].append(float(v))
    series = {}
    for sid, metrics in by_system.items():
        series[sid] = {
            k: {
                "n": len(vs),
                "mean": (sum(vs) / len(vs)) if vs else None,
            }
            for k, vs in metrics.items()
        }
    return {
        "figure": 7,
        "title": "Agent efficiency",
        "dataset_version": dataset_version,
        "series": series,
        "higher_or_lower": "lower is generally better (cost/latency/calls)",
        "units": "mixed — see metric keys",
    }


def _try_plot_bar(path: Path, title: str, labels: list[str], values: list[float]) -> bool:
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except Exception:
        return False
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(labels, values, color="#4a6fa5")
    ax.set_title(title)
    ax.set_ylabel("value")
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)
    return True


def write_figure_bundle(
    out_dir: Path,
    *,
    figures: Sequence[Mapping[str, Any]],
    also_png: bool = True,
) -> dict[str, Any]:
    """Write JSON figure specs; optionally PNG when matplotlib is available."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for fig in figures:
        name = f"figure_{fig.get('figure', 'x')}"
        json_path = out_dir / f"{name}.json"
        json_path.write_text(json.dumps(fig, indent=2) + "\n")
        entry: dict[str, Any] = {"json": str(json_path)}
        if also_png and fig.get("figure") == 5:
            summary = fig.get("summary") or {}
            counts = summary.get("counts") or {}
            labels = list(counts.keys())
            values = [float(counts[k]) for k in labels]
            png = out_dir / f"{name}.png"
            if labels and _try_plot_bar(png, fig.get("title", name), labels, values):
                entry["png"] = str(png)
        written.append(entry)
    index = {"figures": written}
    (out_dir / "index.json").write_text(json.dumps(index, indent=2) + "\n")
    return index

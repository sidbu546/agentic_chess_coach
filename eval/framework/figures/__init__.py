"""Figure generation utilities — matplotlib optional; always emit JSON summaries."""

from .generate import (
    dataset_composition,
    six_dim_quality,
    preference_bars,
    efficiency_summary,
    write_figure_bundle,
)

__all__ = [
    "dataset_composition",
    "six_dim_quality",
    "preference_bars",
    "efficiency_summary",
    "write_figure_bundle",
]

"""Case-level paired resampling for uncertainty intervals."""

from __future__ import annotations

import random
from statistics import mean
from typing import Sequence


def paired_mean_diff_ci(
    diffs: Sequence[float],
    *,
    n_boot: int = 5000,
    alpha: float = 0.05,
    seed: int = 64,
) -> dict[str, float | int | None]:
    """Bootstrap percentile CI for mean paired difference.

    Treat each entry as one independent case (or pre-aggregated case mean).
    Do not pass multiple raters of the same case as independent units.
    """
    if not diffs:
        return {"n": 0, "mean": None, "ci_low": None, "ci_high": None, "n_boot": n_boot}
    vals = list(diffs)
    rng = random.Random(seed)
    means: list[float] = []
    n = len(vals)
    for _ in range(n_boot):
        sample = [vals[rng.randrange(n)] for _ in range(n)]
        means.append(mean(sample))
    means.sort()
    lo = means[int((alpha / 2) * n_boot)]
    hi = means[int((1 - alpha / 2) * n_boot) - 1]
    return {
        "n": n,
        "mean": mean(vals),
        "ci_low": lo,
        "ci_high": hi,
        "n_boot": n_boot,
        "alpha": alpha,
        "seed": seed,
    }

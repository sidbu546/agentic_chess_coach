"""Inter-rater agreement helpers (protocol v1.0)."""

from __future__ import annotations

from collections import Counter
from typing import Hashable, Sequence


def percent_agreement(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    if len(a) != len(b) or not a:
        return None
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def cohens_kappa(a: Sequence[Hashable], b: Sequence[Hashable]) -> float | None:
    """Unweighted Cohen's kappa for nominal labels."""
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    labels = sorted(set(a) | set(b), key=lambda x: str(x))
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum((ca[l] / n) * (cb[l] / n) for l in labels)
    if pe == 1:
        return 1.0 if po == 1 else None
    return (po - pe) / (1 - pe)


def weighted_cohens_kappa(
    a: Sequence[int],
    b: Sequence[int],
    *,
    weights: str = "quadratic",
) -> float | None:
    """Weighted Cohen's kappa for ordinal 1–5 scores.

    Only pairs where both ratings are integers in 1..5 are used.
    """
    pairs = [(x, y) for x, y in zip(a, b) if isinstance(x, int) and isinstance(y, int)]
    if not pairs:
        return None
    labels = list(range(1, 6))
    n = len(pairs)
    obs = Counter(pairs)
    marg_a = Counter(x for x, _ in pairs)
    marg_b = Counter(y for _, y in pairs)

    def w(i: int, j: int) -> float:
        d = abs(i - j)
        if weights == "linear":
            return 1 - d / 4
        # quadratic
        return 1 - (d / 4) ** 2

    po = sum(w(i, j) * obs[(i, j)] for i in labels for j in labels) / n
    pe = sum(
        w(i, j) * (marg_a[i] / n) * (marg_b[j] / n) for i in labels for j in labels
    )
    if pe == 1:
        return 1.0 if po == 1 else None
    return (po - pe) / (1 - pe)

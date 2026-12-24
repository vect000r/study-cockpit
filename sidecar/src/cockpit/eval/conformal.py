import math
from collections.abc import Sequence

RANK_DIGITS = 9


def quantile(values: Sequence[float], level: float) -> float:
    ordered = sorted(values)
    position = level * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def conformal_threshold(scores: Sequence[float], alpha: float) -> float | None:
    if not scores:
        return None
    ordered = sorted(scores)
    rank = math.ceil(round((len(ordered) + 1) * (1 - alpha), RANK_DIGITS))
    return ordered[min(rank, len(ordered)) - 1]


def accepts(score: float, threshold: float | None) -> bool:
    return threshold is not None and score <= threshold

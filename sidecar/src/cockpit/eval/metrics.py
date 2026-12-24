from collections.abc import Collection, Sequence

Target = tuple[str, int]
Ranked = Sequence[Collection[Target]]


def relevant(chunk: Collection[Target], expected: Collection[Target]) -> bool:
    return not set(chunk).isdisjoint(expected)


def first_relevant_rank(ranked: Ranked, expected: Collection[Target]) -> int | None:
    for rank, chunk in enumerate(ranked, start=1):
        if relevant(chunk, expected):
            return rank
    return None


def recall_at_k(ranked: Ranked, expected: Collection[Target], k: int) -> float:
    wanted = set(expected)
    if not wanted:
        return 0.0
    covered: set[Target] = set()
    for chunk in ranked[:k]:
        covered.update(wanted.intersection(chunk))
    return len(covered) / len(wanted)


def hit_at_k(ranked: Ranked, expected: Collection[Target], k: int) -> float:
    return 1.0 if any(relevant(chunk, expected) for chunk in ranked[:k]) else 0.0


def reciprocal_rank(ranked: Ranked, expected: Collection[Target]) -> float:
    rank = first_relevant_rank(ranked, expected)
    return 0.0 if rank is None else 1.0 / rank


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def auroc(scores: Sequence[float], positives: Sequence[bool]) -> float | None:
    high = [score for score, positive in zip(scores, positives, strict=True) if positive]
    low = [score for score, positive in zip(scores, positives, strict=True) if not positive]
    if not high or not low:
        return None
    wins = sum((a > b) + 0.5 * (a == b) for a in high for b in low)
    return wins / (len(high) * len(low))

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cockpit.eval import metrics

A1 = ("a", 1)
A2 = ("a", 2)
B1 = ("b", 1)
C3 = ("c", 3)

page = st.tuples(st.sampled_from("abc"), st.integers(1, 4))
chunk = st.frozensets(page, max_size=3)
ranking = st.lists(chunk, max_size=12)
wanted = st.frozensets(page, min_size=1, max_size=4)


def test_hand_worked_ranking() -> None:
    ranked = [{B1}, {A1, C3}, {A2}]
    expected = {A1, A2, ("d", 9)}
    assert metrics.first_relevant_rank(ranked, expected) == 2
    assert metrics.recall_at_k(ranked, expected, 1) == 0.0
    assert metrics.recall_at_k(ranked, expected, 2) == pytest.approx(1 / 3)
    assert metrics.recall_at_k(ranked, expected, 3) == pytest.approx(2 / 3)
    assert metrics.hit_at_k(ranked, expected, 1) == 0.0
    assert metrics.hit_at_k(ranked, expected, 2) == 1.0
    assert metrics.reciprocal_rank(ranked, expected) == 0.5


def test_empty_results_score_zero() -> None:
    assert metrics.recall_at_k([], {A1}, 5) == 0.0
    assert metrics.hit_at_k([], {A1}, 5) == 0.0
    assert metrics.reciprocal_rank([], {A1}) == 0.0
    assert metrics.first_relevant_rank([], {A1}) is None


def test_no_expected_targets_scores_zero() -> None:
    assert metrics.recall_at_k([{A1}], set(), 3) == 0.0


def test_mean_of_nothing_is_zero() -> None:
    assert metrics.mean([]) == 0.0
    assert metrics.mean([1.0, 0.0]) == 0.5


@given(ranking, wanted, st.integers(1, 11))
def test_recall_and_hit_never_decrease_with_k(ranked, expected, k) -> None:
    assert metrics.recall_at_k(ranked, expected, k + 1) >= metrics.recall_at_k(ranked, expected, k)
    assert metrics.hit_at_k(ranked, expected, k + 1) >= metrics.hit_at_k(ranked, expected, k)


@given(ranking, wanted)
def test_reciprocal_rank_is_a_probability(ranked, expected) -> None:
    assert 0.0 <= metrics.reciprocal_rank(ranked, expected) <= 1.0


@given(ranking, wanted, st.integers(1, 12))
def test_scores_stay_between_zero_and_one(ranked, expected, k) -> None:
    assert 0.0 <= metrics.recall_at_k(ranked, expected, k) <= 1.0
    assert metrics.hit_at_k(ranked, expected, k) in (0.0, 1.0)


@given(ranking, wanted)
def test_relevant_top_hit_gives_full_reciprocal_rank(ranked, expected) -> None:
    top = frozenset({next(iter(expected))})
    assert metrics.reciprocal_rank([top, *ranked], expected) == 1.0


@given(wanted, st.integers(1, 12))
def test_empty_ranking_scores_zero(expected, k) -> None:
    assert metrics.recall_at_k([], expected, k) == 0.0
    assert metrics.reciprocal_rank([], expected) == 0.0


@given(ranking, wanted)
def test_hit_at_rank_matches_first_relevant(ranked, expected) -> None:
    rank = metrics.first_relevant_rank(ranked, expected)
    for k in range(1, len(ranked) + 1):
        assert metrics.hit_at_k(ranked, expected, k) == (1.0 if rank and rank <= k else 0.0)


def test_auroc_hand_worked() -> None:
    assert metrics.auroc([0.9, 0.8, 0.3, 0.1], [True, False, True, False]) == 0.75
    assert metrics.auroc([0.9, 0.8, 0.2, 0.1], [True, True, False, False]) == 1.0
    assert metrics.auroc([0.1, 0.2, 0.8, 0.9], [True, True, False, False]) == 0.0


def test_auroc_counts_ties_as_half() -> None:
    assert metrics.auroc([0.5, 0.5], [True, False]) == 0.5


def test_auroc_needs_both_classes() -> None:
    assert metrics.auroc([0.1, 0.2], [True, True]) is None
    assert metrics.auroc([], []) is None


@given(st.lists(st.tuples(st.floats(0, 1), st.booleans()), min_size=2, max_size=30))
def test_auroc_flips_when_scores_are_negated(pairs) -> None:
    values = [value for value, _ in pairs]
    labels = [label for _, label in pairs]
    forward = metrics.auroc(values, labels)
    backward = metrics.auroc([-value for value in values], labels)
    if forward is None:
        assert backward is None
    else:
        assert forward + backward == pytest.approx(1.0)

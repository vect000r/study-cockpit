import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from cockpit.eval import acse
from cockpit.eval.acse import AcseParams, Constants

E1 = [1.0, 0.0]
E2 = [0.0, 1.0]
CLOSE = [0.7, math.sqrt(1 - 0.49)]
EPSILON = 0.35
TWO_MEANINGS = [E1, E1, E2]
UNIT = st.floats(0, 1, allow_nan=False)


def entropy_of(first: float, second: float) -> float:
    return -(first * math.log(first) + second * math.log(second)) / math.log(2)


def test_default_parameters_are_the_papers() -> None:
    params = AcseParams()
    assert params.epsilon == 0.35
    assert params.gamma == 0.75
    assert params.weights == (0.2, 0.2, 0.2, 0.2, 0.2)


@pytest.mark.parametrize(
    "field,value",
    [
        ("epsilon", 0.0),
        ("epsilon", 1.0),
        ("gamma", 0.4),
        ("gamma", 1.1),
        ("weights", (0.5, 0.5, 0.5, 0.0, 0.0)),
        ("weights", (1.2, -0.2, 0.0, 0.0, 0.0)),
    ],
)
def test_invalid_parameters_are_rejected(field, value) -> None:
    with pytest.raises(ValidationError):
        AcseParams(**{field: value})


def test_identical_vectors_form_one_cluster() -> None:
    assert acse.average_linkage([E1, E1, E1], EPSILON) == [[0, 1, 2]]


def test_orthogonal_vectors_stay_apart() -> None:
    assert acse.average_linkage([E1, E2, E1], EPSILON) == [[0, 2], [1]]


def test_the_threshold_decides_whether_close_vectors_merge() -> None:
    assert acse.average_linkage([E1, CLOSE], 0.35) == [[0, 1]]
    assert acse.average_linkage([E1, CLOSE], 0.2) == [[0], [1]]


def test_average_linkage_uses_the_mean_of_pairwise_distances() -> None:
    far = [math.cos(math.acos(0.7) * 2), math.sin(math.acos(0.7) * 2)]
    assert acse.average_linkage([E1, CLOSE, far], 0.31) == [[0, 1], [2]]
    assert acse.average_linkage([E1, CLOSE, far], 0.7) == [[0, 1, 2]]


def test_soft_assignments_follow_the_two_meaning_example() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    assert soft.members == [[0, 1], [2]]
    assert soft.affinity[0] == pytest.approx([1.0, 0.5])
    assert soft.assignments[0] == pytest.approx([2 / 3, 1 / 3])
    assert soft.assignments[2] == pytest.approx([1 / 3, 2 / 3])
    assert soft.mass == pytest.approx([5 / 9, 4 / 9])
    assert sum(soft.mass) == pytest.approx(1.0)


def test_entropy_is_normalised_by_cluster_count() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    assert acse.normalised_entropy(soft) == pytest.approx(entropy_of(5 / 9, 4 / 9))
    balanced = acse.soft_cluster([E1, E2], EPSILON)
    assert acse.normalised_entropy(balanced) == pytest.approx(1.0)


def test_a_single_cluster_has_zero_entropy() -> None:
    assert acse.normalised_entropy(acse.soft_cluster([E1, E1], EPSILON)) == 0.0


def test_dominant_cluster_and_representative_response() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    assert acse.dominant_cluster(soft) == 0
    assert acse.dominant_size(soft) == 2
    assert acse.representative(soft) == 0


def test_dispersion_is_zero_for_a_tight_cluster_and_positive_otherwise() -> None:
    assert acse.dispersion(acse.soft_cluster([E1, E1, E2], EPSILON)) == 0.0
    spread = acse.soft_cluster([E1, CLOSE], EPSILON)
    centroid = spread.centroids[0]
    expected = sum(1 - acse.cosine(vector, centroid) for vector in (E1, CLOSE)) / 4
    assert acse.dispersion(spread) == pytest.approx(expected)
    assert expected > 0


def test_reference_constants_use_median_and_quantile() -> None:
    softs = [acse.soft_cluster(TWO_MEANINGS, EPSILON), acse.soft_cluster([E1, E1, E1], EPSILON)]
    constants = acse.reference_constants(softs, 0.75)
    assert constants.kappa == 2.5
    assert constants.tau_ref == pytest.approx(0.75 * entropy_of(5 / 9, 4 / 9))


def test_margin_vanishes_above_the_reference_and_is_one_at_zero_entropy() -> None:
    assert acse.margin(0.9, 0.5) == 0.0
    assert acse.margin(0.0, 0.5) == 1.0
    assert acse.margin(0.25, 0.5) == pytest.approx(0.5)
    assert acse.margin(0.0, 0.0) == 0.0


def test_inflation_endpoints() -> None:
    assert acse.inflation(0.0) == 1.0
    assert acse.inflation(1.0) == 2.0
    assert acse.inflation(0.5) == pytest.approx(4 / 3)


def test_adjusted_uncertainty_matches_the_odds_formula() -> None:
    entropy, factor = 0.4, 1.5
    odds = factor * entropy / (1 - entropy)
    assert acse.adjusted_uncertainty(entropy, factor) == pytest.approx(odds / (1 + odds))


@given(UNIT, st.floats(1, 2))
def test_adjusted_uncertainty_is_bounded_and_never_lower(entropy, factor) -> None:
    adjusted = acse.adjusted_uncertainty(entropy, factor)
    assert entropy - 1e-12 <= adjusted <= 1 + 1e-12


@given(UNIT, st.floats(1, 2), st.floats(1, 2))
def test_adjusted_uncertainty_grows_with_the_factor(entropy, first, second) -> None:
    low, high = sorted((first, second))
    assert (
        acse.adjusted_uncertainty(entropy, low) <= acse.adjusted_uncertainty(entropy, high) + 1e-12
    )


@given(st.floats(0, 1), st.floats(0, 1), st.floats(1, 2))
def test_adjusted_uncertainty_keeps_the_order_of_entropies(first, second, factor) -> None:
    low, high = sorted((first, second))
    assert acse.adjusted_uncertainty(low, factor) <= acse.adjusted_uncertainty(high, factor) + 1e-12


def test_score_prompt_combines_the_five_features() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    constants = Constants(kappa=1.0, tau_ref=0.5)
    score = acse.score_prompt(soft, constants, AcseParams())
    entropy = entropy_of(5 / 9, 4 / 9)
    brittleness = 0.2 * (entropy + 0.0 + 0.0 + 0.5 + 0.0)
    assert score.entropy == pytest.approx(entropy)
    assert score.centroid_distance == 0.0
    assert score.dispersion == 0.0
    assert score.sparsity == 0.5
    assert score.margin == 0.0
    assert score.brittleness == pytest.approx(brittleness)
    assert score.inflation == pytest.approx(2 / (2 - brittleness))
    assert score.adjusted == pytest.approx(
        acse.adjusted_uncertainty(entropy, 2 / (2 - brittleness))
    )
    assert (score.clusters, score.dominant_size, score.returned) == (2, 2, 0)


def test_weights_change_the_brittleness() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    constants = Constants(kappa=1.0, tau_ref=0.5)
    only_sparsity = AcseParams(weights=(0.0, 0.0, 0.0, 1.0, 0.0))
    assert acse.score_prompt(soft, constants, only_sparsity).brittleness == 0.5


def test_unanimous_prompt_scores_zero_even_with_sparse_support() -> None:
    soft = acse.soft_cluster([E1, E1, E1], EPSILON)
    score = acse.score_prompt(soft, Constants(kappa=9.0, tau_ref=0.5), AcseParams())
    assert score.entropy == 0.0
    assert score.adjusted == 0.0
    assert score.sparsity == 1.0


def test_score_prompts_returns_constants_and_one_score_per_prompt() -> None:
    softs = [acse.soft_cluster(TWO_MEANINGS, EPSILON), acse.soft_cluster([E1, E1, E1], EPSILON)]
    constants, scores = acse.score_prompts(softs, AcseParams())
    assert constants.kappa == 2.5
    assert len(scores) == 2
    assert scores[0].adjusted > scores[1].adjusted


def test_response_conformity_and_non_conformity() -> None:
    soft = acse.soft_cluster(TWO_MEANINGS, EPSILON)
    conformity = acse.response_conformity(soft)
    assert conformity == pytest.approx([10 / 27, 10 / 27, 8 / 27])
    assert acse.non_conformity(0.4, 10 / 27) == pytest.approx((0.4 + 1 - 10 / 27) / 2)

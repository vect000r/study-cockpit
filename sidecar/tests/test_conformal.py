import pytest
from hypothesis import given
from hypothesis import strategies as st

from cockpit.eval import conformal

scores = st.lists(st.floats(0, 1, allow_nan=False), min_size=1, max_size=40)
alphas = st.floats(0.01, 0.99)


def test_quantile_interpolates_linearly() -> None:
    assert conformal.quantile([4.0, 1.0, 3.0, 2.0], 0.0) == 1.0
    assert conformal.quantile([4.0, 1.0, 3.0, 2.0], 1.0) == 4.0
    assert conformal.quantile([4.0, 1.0, 3.0, 2.0], 0.5) == pytest.approx(2.5)
    assert conformal.quantile([7.0], 0.75) == 7.0


def test_threshold_is_the_corrected_order_statistic() -> None:
    values = [float(value) for value in range(1, 10)]
    assert conformal.conformal_threshold(values, 0.1) == 9.0
    assert conformal.conformal_threshold(values, 0.5) == 5.0
    assert conformal.conformal_threshold(values, 0.8) == 2.0


def test_rank_is_not_pushed_up_by_float_rounding() -> None:
    values = [float(value) for value in range(1, 10)]
    assert conformal.conformal_threshold(values, 0.7) == 3.0


def test_threshold_is_clamped_to_the_largest_score() -> None:
    assert conformal.conformal_threshold([1.0, 2.0], 0.01) == 2.0


def test_no_calibration_scores_means_no_threshold() -> None:
    assert conformal.conformal_threshold([], 0.1) is None
    assert not conformal.accepts(0.0, None)


def test_accepts_is_inclusive() -> None:
    assert conformal.accepts(0.4, 0.4)
    assert not conformal.accepts(0.41, 0.4)


@given(scores, alphas)
def test_threshold_covers_at_least_one_minus_alpha_of_calibration(values, alpha) -> None:
    threshold = conformal.conformal_threshold(values, alpha)
    assert threshold in values
    covered = sum(value <= threshold for value in values) / len(values)
    assert covered >= 1 - alpha - 1e-9

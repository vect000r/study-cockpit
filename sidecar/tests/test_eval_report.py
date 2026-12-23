from pathlib import Path

import pytest

from cockpit.eval import baseline, report
from cockpit.eval.baseline import Baseline
from cockpit.eval.runner import EvalResults, read_results

FIXTURES = Path(__file__).parent / "fixtures"
TOLERANCE = 0.02


@pytest.fixture(scope="module")
def results() -> EvalResults:
    return read_results(FIXTURES / "eval_results.json")


def lowered(results: EvalResults, **overrides: float | None) -> Baseline:
    return Baseline(metrics={**baseline.headline(results), **overrides})


def test_report_matches_the_golden_file(results) -> None:
    expected = (FIXTURES / "eval_report.md").read_text(encoding="utf-8")
    assert report.render(results) == expected


def test_report_with_baseline_changes_matches_the_golden_file(results) -> None:
    reference = lowered(results, mrr=0.8, faithfulness=0.9, refusal_accuracy=None)
    changes = baseline.compare(reference, results, TOLERANCE)
    expected = (FIXTURES / "eval_report_changes.md").read_text(encoding="utf-8")
    assert report.render(results, changes) == expected


def test_report_stays_short(results) -> None:
    assert len(report.render(results).splitlines()) <= 60


def test_worst_items_are_capped_and_name_a_reason(results) -> None:
    worst = report.worst_items(results)
    assert 0 < len(worst) <= report.WORST
    assert all(reasons for _, reasons in worst)


def test_problems_for_a_missed_page_and_a_fake_quote(results) -> None:
    assert "expected page not retrieved" in report.problems(results, "g23")
    assert any(text.startswith("faithfulness") for text in report.problems(results, "g33"))


def test_problems_flag_both_kinds_of_wrong_refusal(results) -> None:
    assert "false refusal" in report.problems(results, "g32")
    assert "missed refusal" in report.problems(results, "g38")


def test_identical_run_has_no_regressions(results) -> None:
    changes = baseline.compare(baseline.make_baseline(results), results, TOLERANCE)
    assert baseline.regressions(changes) == []
    assert all(change.delta == 0 for change in changes if change.delta is not None)


def test_drop_beyond_tolerance_names_the_metric(results) -> None:
    changes = baseline.compare(lowered(results, mrr=0.9), results, TOLERANCE)
    assert [change.metric for change in baseline.regressions(changes)] == ["mrr"]


def test_drop_within_tolerance_passes(results) -> None:
    current = baseline.headline(results)["mrr"]
    reference = lowered(results, mrr=current + TOLERANCE / 2)
    assert baseline.regressions(baseline.compare(reference, results, TOLERANCE)) == []


def test_improvement_is_not_a_regression(results) -> None:
    changes = baseline.compare(lowered(results, mrr=0.1), results, TOLERANCE)
    assert baseline.regressions(changes) == []
    assert report.arrow(next(change for change in changes if change.metric == "mrr")).startswith(
        "↑"
    )


def test_metric_missing_now_counts_as_a_regression(results) -> None:
    reference = lowered(results, made_up_metric=0.5)
    changes = baseline.compare(reference, results, TOLERANCE)
    assert [change.metric for change in baseline.regressions(changes)] == ["made_up_metric"]


def test_metric_without_a_baseline_value_is_not_compared(results) -> None:
    changes = baseline.compare(lowered(results, mrr=None), results, TOLERANCE)
    assert baseline.regressions(changes) == []


def test_baseline_file_round_trip(results, tmp_path: Path) -> None:
    path = tmp_path / "nested" / "baseline.json"
    saved = baseline.make_baseline(results)
    baseline.save_baseline(saved, path)
    assert baseline.load_baseline(path) == saved
    assert path.read_text(encoding="utf-8").endswith("\n")

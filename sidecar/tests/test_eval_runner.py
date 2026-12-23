import json
from pathlib import Path

import pytest

from cockpit.eval import runner
from cockpit.eval.runner import EvalOptions

GOLDEN = Path(__file__).parent.parent / "eval" / "golden" / "demo.yaml"


@pytest.fixture(scope="module")
def results():
    return runner.run_eval_sync(EvalOptions(golden=GOLDEN))


def failures(results) -> list[tuple[str, str | None]]:
    return [(run.item_id, run.error) for run in results.answers.runs if run.error]


def test_default_run_covers_retrieval_and_answers(results) -> None:
    assert results.retrieval.overall.count > 0
    assert results.answers.aggregate.items == len(results.answers.runs) > 0
    assert failures(results) == []
    assert results.answers.aggregate.errors == 0


def test_metadata_describes_the_run(results) -> None:
    meta = results.meta
    assert meta.schema_version == runner.SCHEMA_VERSION
    assert (meta.embedder, meta.backend, meta.judge) == ("hash", "mock", False)
    assert meta.golden_file == "demo.yaml"
    assert len(meta.golden_sha256) == 64
    assert meta.git_sha
    assert meta.date.endswith("+00:00")


def test_planted_faults_show_in_the_aggregates(results) -> None:
    aggregate = results.answers.aggregate
    assert aggregate.confusion.false_refusals >= 1
    assert aggregate.confusion.missed_refusals >= 1
    assert aggregate.faithfulness is not None and aggregate.faithfulness < 1.0


def test_limit_caps_the_answer_run() -> None:
    limited = runner.run_eval_sync(EvalOptions(golden=GOLDEN, limit=3))
    assert failures(limited) == []
    assert len(limited.answers.runs) == 3
    assert limited.meta.limit == 3


def test_results_round_trip_through_json(results, tmp_path: Path) -> None:
    path = runner.write_results(results, tmp_path / "out")
    assert path.name == runner.RESULTS_FILE
    assert json.loads(path.read_text(encoding="utf-8"))["meta"]["schema_version"] == 1
    assert runner.read_results(path) == results


def test_two_runs_agree_apart_from_the_date(results) -> None:
    again = runner.run_eval_sync(EvalOptions(golden=GOLDEN))
    assert failures(again) == []
    first = results.model_dump()
    second = again.model_dump()
    first["meta"].pop("date")
    second["meta"].pop("date")
    assert first == second


def test_unknown_embedder_is_rejected() -> None:
    with pytest.raises(ValueError):
        runner.run_eval_sync(EvalOptions(golden=GOLDEN, embedder="magic"))

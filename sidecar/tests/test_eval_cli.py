import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cockpit.cli import app
from cockpit.eval import cli as eval_cli
from cockpit.eval.baseline import load_baseline, save_baseline

runner = CliRunner()
LIMIT = ["--limit", "3"]


def invoke(*args: str):
    return runner.invoke(app, ["eval", *args])


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    root = tmp_path_factory.mktemp("eval-cli")
    baseline = root / "baseline.json"
    done = invoke(
        *LIMIT, "--update-baseline", "--baseline", str(baseline), "--out", str(root / "a")
    )
    assert done.exit_code == 0, done.output
    return root, baseline


def test_run_writes_results_and_report(prepared) -> None:
    root, _ = prepared
    results = json.loads((root / "a" / "results.json").read_text(encoding="utf-8"))
    assert results["meta"]["backend"] == "mock"
    assert (root / "a" / eval_cli.REPORT_FILE).read_text(encoding="utf-8").startswith("# RAG")


def test_update_baseline_writes_the_metrics(prepared) -> None:
    _, baseline = prepared
    assert set(load_baseline(baseline).metrics) >= {"mrr", "faithfulness", "refusal_accuracy"}


def test_matching_baseline_passes(prepared) -> None:
    root, baseline = prepared
    done = invoke(*LIMIT, "--baseline", str(baseline), "--out", str(root / "b"))
    assert done.exit_code == 0, done.output
    assert "Regressions: none" in (root / "b" / "report.md").read_text(encoding="utf-8")


def test_raised_baseline_value_fails_and_names_the_metric(prepared) -> None:
    root, baseline = prepared
    stricter = load_baseline(baseline)
    stricter.metrics["mrr"] = 1.5
    target = root / "strict.json"
    save_baseline(stricter, target)
    done = invoke(*LIMIT, "--baseline", str(target), "--out", str(root / "c"))
    assert done.exit_code == eval_cli.REGRESSION
    assert "mrr" in done.output


@pytest.mark.parametrize("flags", [["--backend", "claude"], ["--judge"]])
def test_claude_runs_refuse_without_yes(flags, tmp_path: Path) -> None:
    done = invoke(*flags, "--out", str(tmp_path / "out"))
    assert done.exit_code == eval_cli.USAGE_ERROR
    assert "--yes" in done.output
    assert "claude CLI runs" in done.output
    assert not (tmp_path / "out").exists()


def test_confirmation_message_counts_the_limited_run() -> None:
    options = eval_cli.EvalOptions(golden=eval_cli.DEFAULT_GOLDEN, backend="claude", limit=4)
    assert eval_cli.needs_confirmation(options) == [
        "--backend claude starts about 4 claude CLI runs"
    ]


def test_mock_run_needs_no_confirmation() -> None:
    assert eval_cli.needs_confirmation(eval_cli.EvalOptions(golden=eval_cli.DEFAULT_GOLDEN)) == []


def test_unknown_embedder_is_a_usage_error() -> None:
    assert invoke("--embedder", "magic").exit_code == eval_cli.USAGE_ERROR


@pytest.mark.parametrize("text", ["", "a,b", "0,3", "1,,3"])
def test_bad_k_list_is_rejected(text: str) -> None:
    with pytest.raises(ValueError):
        eval_cli.parse_ks(text)
    assert invoke("--k", text).exit_code != 0


def test_k_list_parses() -> None:
    assert eval_cli.parse_ks("1,3,5,8") == (1, 3, 5, 8)

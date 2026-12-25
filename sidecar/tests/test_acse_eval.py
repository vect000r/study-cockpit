import asyncio
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cockpit.cli import app
from cockpit.eval import cli as eval_cli
from cockpit.eval import report
from cockpit.eval.acse_eval import TOO_FEW, AcseOptions, evaluate_acse
from cockpit.eval.acse_samplers import BackendSampler, MockSampler, plain_text
from cockpit.eval.answers import ItemRun
from cockpit.eval.golden import load_golden
from cockpit.eval.models import Expected, GoldenItem
from cockpit.eval.runner import EvalOptions, EvalResults, read_results, run_eval_sync, write_results

GOLDEN = Path(__file__).parent.parent / "eval" / "golden" / "demo.yaml"
FIXTURES = Path(__file__).parent / "fixtures"
VECTORS = {"a": [1.0, 0.0], "b": [0.0, 1.0]}


class LetterEmbedder:
    dim = 2

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [VECTORS[text] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return VECTORS[text]


class Scripted:
    def __init__(self, samples: dict[str, list[str]]) -> None:
        self.samples = samples

    async def sample(self, item: GoldenItem, count: int) -> list[str]:
        return self.samples[item.id][:count]


def item(item_id: str, reference: str = "a", answerable: bool = True) -> GoldenItem:
    return GoldenItem(
        id=item_id,
        question="question",
        lang="en",
        scope="course",
        answerable=answerable,
        expected=[Expected(doc="doc", pages=[1])] if answerable else [],
        reference_answer=reference,
        key_quotes=["quote"] if answerable else [],
    )


def run(items, scripted, **options):
    return asyncio.run(
        evaluate_acse(items, Scripted(scripted), LetterEmbedder(), AcseOptions(**options))
    )


def test_confident_correct_item_ranks_below_wrong_split_item() -> None:
    result = run(
        [item("one"), item("two")],
        {"one": ["a"] * 4, "two": ["b", "b", "b", "a"]},
        samples=4,
    )
    first, second = result.items
    assert first.correct is True and second.correct is False
    assert first.score.adjusted == 0.0
    assert second.score.adjusted > first.score.adjusted
    assert result.auroc == 1.0
    assert result.scored == 2


def test_conformal_thresholds_come_from_the_correct_items() -> None:
    result = run(
        [item("one"), item("two")],
        {"one": ["a"] * 4, "two": ["b", "b", "b", "a"]},
        samples=4,
    )
    first, second = result.items
    assert result.tau_hat == 0.0
    assert first.accepted is True and second.accepted is False
    assert result.accept_rate == 0.5
    assert result.selective_risk == 0.0
    assert result.correct_rate == 0.5
    assert first.set_size == 4


def test_unanswerable_items_are_left_out() -> None:
    result = run([item("one"), item("two", answerable=False)], {"one": ["a"] * 3}, samples=3)
    assert [entry.item_id for entry in result.items] == ["one"]


def test_too_few_samples_is_an_error_not_a_score() -> None:
    result = run([item("one"), item("two")], {"one": ["a"], "two": ["a", "a"]}, samples=2)
    assert result.items[0].error == TOO_FEW
    assert result.items[0].score is None
    assert result.scored == 1


def test_nothing_usable_gives_empty_statistics() -> None:
    result = run([item("one")], {"one": []}, samples=2)
    assert result.scored == 0
    assert result.auroc is None
    assert result.kappa is None


def test_limit_counts_golden_items_before_filtering() -> None:
    items = [item("one"), item("two")]
    result = asyncio.run(
        evaluate_acse(
            items,
            Scripted({"one": ["a", "a"], "two": ["a", "a"]}),
            LetterEmbedder(),
            AcseOptions(samples=2),
            limit=1,
        )
    )
    assert [entry.item_id for entry in result.items] == ["one"]


def test_all_correct_has_no_auroc() -> None:
    result = run([item("one"), item("two")], {"one": ["a"] * 3, "two": ["a"] * 3}, samples=3)
    assert result.auroc is None
    assert result.selective_risk == 0.0


def test_mock_sampler_is_deterministic_and_draws_from_golden_answers() -> None:
    items = load_golden(GOLDEN).items
    sampler = MockSampler(items)
    target = next(entry for entry in items if entry.answerable)
    first = asyncio.run(sampler.sample(target, 10))
    second = asyncio.run(MockSampler(items).sample(target, 10))
    assert first == second
    assert len(first) == 10
    answers = {entry.reference_answer for entry in items if entry.answerable}
    prefixes = {answer.rsplit(" ", 1)[0] for answer in answers} | answers
    assert all(text in prefixes for text in first)


def test_mock_sampler_mixes_confident_and_uncertain_items() -> None:
    items = load_golden(GOLDEN).items
    sampler = MockSampler(items)
    distinct = {
        len({text.split(" ")[0] + str(len(text)) for text in asyncio.run(sampler.sample(i, 10))})
        for i in items
        if i.answerable
    }
    assert len(distinct) > 2


def test_plain_text_strips_citation_markers() -> None:
    draft = 'Mitochondria make energy. [[cite:d1:0001|"make energy"]] They are small.'
    assert plain_text(draft) == "Mitochondria make energy. They are small."


def test_backend_sampler_collects_each_draft() -> None:
    class Session:
        def __init__(self) -> None:
            self.calls = 0

        async def run_item(self, target: GoldenItem) -> ItemRun:
            self.calls += 1
            draft = None if self.calls == 2 else f"answer {self.calls}"
            return ItemRun(item_id=target.id, draft=draft)

    session = Session()
    texts = asyncio.run(BackendSampler(session).sample(item("one"), 3))
    assert texts == ["answer 1", "answer 3"]


@pytest.fixture(scope="module")
def results() -> EvalResults:
    return run_eval_sync(EvalOptions(golden=GOLDEN, acse=True, samples=6))


def test_runner_attaches_acse_only_when_asked(results) -> None:
    plain = run_eval_sync(EvalOptions(golden=GOLDEN, limit=2))
    assert plain.acse is None
    golden = load_golden(GOLDEN)
    assert results.acse is not None
    assert results.acse.scored == sum(entry.answerable for entry in golden.items)
    assert results.acse.samples == 6
    assert results.acse.auroc is not None
    assert 0.0 <= results.acse.auroc <= 1.0


def test_runner_results_are_reproducible(results) -> None:
    again = run_eval_sync(EvalOptions(golden=GOLDEN, acse=True, samples=6))
    assert again.acse == results.acse


def test_results_json_round_trip(results, tmp_path: Path) -> None:
    path = write_results(results, tmp_path)
    assert read_results(path).acse == results.acse
    assert '"auroc"' in path.read_text(encoding="utf-8")


def test_report_has_an_acse_section_only_with_acse(results) -> None:
    text = report.render(results)
    assert "## ACSE" in text
    assert f"| AUROC of adjusted uncertainty against errors | {results.acse.auroc:.3f} |" in text
    baseline_only = read_results(FIXTURES / "eval_results.json")
    assert "## ACSE" not in report.render(baseline_only)


def test_confirmation_lists_acse_runs_for_the_real_backend() -> None:
    mock = EvalOptions(golden=GOLDEN, acse=True)
    assert eval_cli.needs_confirmation(mock) == []
    real = EvalOptions(golden=GOLDEN, acse=True, backend="claude", samples=3, limit=4)
    lines = eval_cli.needs_confirmation(real)
    assert any(line.startswith("--acse starts about") for line in lines)
    answerable = sum(entry.answerable for entry in load_golden(GOLDEN).items[:4])
    assert f"about {answerable * 3} more" in lines[-1]


def test_cli_refuses_the_real_backend_without_yes() -> None:
    done = CliRunner().invoke(app, ["eval", "--acse", "--backend", "claude", "--limit", "2"])
    assert done.exit_code == eval_cli.USAGE_ERROR
    assert "--acse starts about" in done.output


def test_cli_rejects_a_single_sample() -> None:
    done = CliRunner().invoke(app, ["eval", "--acse", "--samples", "1"])
    assert done.exit_code == eval_cli.USAGE_ERROR
    assert "--samples must be at least" in done.output


def test_cli_writes_acse_results(tmp_path: Path) -> None:
    done = CliRunner().invoke(
        app, ["eval", "--acse", "--samples", "4", "--limit", "6", "--out", str(tmp_path)]
    )
    assert done.exit_code == 0, done.output
    assert read_results(tmp_path / "results.json").acse is not None
    assert "## ACSE" in (tmp_path / eval_cli.REPORT_FILE).read_text(encoding="utf-8")

import asyncio
import os
import sys
from pathlib import Path

import pytest

from cockpit.citations.models import AnswerStatus, Reason
from cockpit.config.store import ConfigStore
from cockpit.eval.answer_eval import evaluate_answers
from cockpit.eval.answers import DATA_DIR_ENV, EvalSession, ItemRun, claude_backend_maker
from cockpit.eval.golden import load_golden
from cockpit.eval.mock_backend import SEARCH_TOOL, MockChatBackend, load_script
from cockpit.eval.scoring import aggregate, score_item, score_runs
from cockpit.index.embedder import HashEmbedder
from cockpit.llm.backend import Final
from cockpit.settings import Settings

GOLDEN = Path(__file__).resolve().parents[1] / "eval" / "golden"


@pytest.fixture(scope="module")
def evaluated(tmp_path_factory: pytest.TempPathFactory):
    golden = load_golden(GOLDEN / "demo.yaml")
    script = load_script(GOLDEN / "demo_answers.yaml")
    source = (GOLDEN / golden.vault).resolve()
    session = EvalSession(
        source,
        tmp_path_factory.mktemp("eval"),
        HashEmbedder(),
        lambda item, current: MockChatBackend(script, item.id, current.search, current.find_chunks),
    )
    runs = asyncio.run(session.run_all(golden.items))
    return golden, source, {run.item_id: run for run in runs}, session


def reasons(run: ItemRun) -> list[Reason]:
    assert run.result is not None
    return [dropped.reason for dropped in run.result.dropped]


def test_every_item_runs_through_the_chat_service(evaluated) -> None:
    golden, _source, runs, _session = evaluated
    assert set(runs) == {item.id for item in golden.items}
    assert all(run.error is None and run.result is not None for run in runs.values())
    assert all(run.tools == [SEARCH_TOOL] for run in runs.values())


def test_clean_items_are_answered_without_drops(evaluated) -> None:
    golden, _source, runs, _session = evaluated
    planted = {"g32", "g33", "g34", "g36", "g38"}
    for item in golden.items:
        if item.id in planted:
            continue
        run = runs[item.id]
        expected = AnswerStatus.answered if item.answerable else AnswerStatus.refused
        assert run.result.status == expected and reasons(run) == [], item.id


def test_planted_faults_show_up_in_the_verified_result(evaluated) -> None:
    _golden, _source, runs, _session = evaluated
    assert reasons(runs["g33"]) == [Reason.not_found]
    assert reasons(runs["g34"]) == [Reason.not_found]
    assert reasons(runs["g36"]) == [Reason.no_citation]
    assert runs["g32"].result.status == AnswerStatus.refused
    assert runs["g38"].result.status == AnswerStatus.answered


def test_source_vault_is_left_untouched(evaluated) -> None:
    _golden, source, _runs, _session = evaluated
    assert not list(source.rglob("Chats"))
    assert not (source / ".cockpit" / "index").exists()


def test_limit_caps_the_run(tmp_path: Path) -> None:
    golden = load_golden(GOLDEN / "demo.yaml")
    script = load_script(GOLDEN / "demo_answers.yaml")
    session = EvalSession(
        (GOLDEN / golden.vault).resolve(),
        tmp_path,
        HashEmbedder(),
        lambda item, current: MockChatBackend(script, item.id, current.search, current.find_chunks),
    )
    runs = asyncio.run(session.run_all(golden.items, limit=2))
    assert [run.item_id for run in runs] == ["g01", "g02"]
    assert asyncio.run(session.run_all(golden.items, limit=0)) == []


def scored(evaluated) -> dict:
    golden, _source, runs, session = evaluated
    scores, total = score_runs(golden.items, list(runs.values()), session.doc_names())
    return {score.item_id: score for score in scores}, total


def test_clean_items_score_perfectly(evaluated) -> None:
    golden, *_ = evaluated
    scores, _total = scored(evaluated)
    planted = {"g32", "g33", "g34", "g36", "g38"}
    for item in golden.items:
        score = scores[item.id]
        assert score.refusal_correct is True or item.id in planted, item.id
        if item.answerable and item.id not in planted:
            assert (score.faithfulness, score.precision, score.page_grounding) == (1.0, 1.0, 1.0)
        elif not item.answerable and item.id not in planted:
            assert score.faithfulness is None and score.page_grounding is None


def test_each_planted_fault_moves_exactly_its_metric(evaluated) -> None:
    scores, _total = scored(evaluated)
    fake_quote, wrong_chunk, no_marker = scores["g33"], scores["g34"], scores["g36"]
    assert (fake_quote.faithfulness, fake_quote.precision) == (0.5, 0.5)
    assert (wrong_chunk.faithfulness, wrong_chunk.precision) == (0.5, 0.5)
    assert (no_marker.faithfulness, no_marker.precision) == (0.5, 1.0)
    assert scores["g32"].refused and scores["g32"].refusal_correct is False
    assert scores["g38"].refused is False and scores["g38"].refusal_correct is False


def test_aggregate_counts_the_confusion_table(evaluated) -> None:
    _scores, total = scored(evaluated)
    assert total.items == 42 and total.errors == 0
    assert total.confusion.model_dump() == {
        "answered": 35,
        "false_refusals": 1,
        "correct_refusals": 5,
        "missed_refusals": 1,
    }
    assert total.refusal_accuracy == 40 / 42
    assert 0.9 < total.faithfulness < 1.0 and 0.9 < total.precision < 1.0


def test_empty_and_failed_runs_never_divide_by_zero(evaluated) -> None:
    golden, *_ = evaluated
    item = golden.by_id("g01")
    failed = score_item(item, ItemRun(item_id="g01", error="no_answer"), {})
    assert failed.error == "no_answer" and failed.refused is None and failed.faithfulness is None
    empty = ItemRun(item_id="g01", draft="", result=evaluated[2]["g37"].result)
    score = score_item(item, empty, {})
    assert score.faithfulness is None and score.precision is None
    assert score.page_grounding is None and score.refusal_correct is False
    nothing = aggregate([failed])
    assert nothing.faithfulness is None and nothing.refusal_accuracy is None
    assert nothing.errors == 1 and aggregate([]).items == 0


def fresh_session(tmp_path: Path, **options) -> EvalSession:
    golden = load_golden(GOLDEN / "demo.yaml")
    script = load_script(GOLDEN / "demo_answers.yaml")
    return EvalSession(
        (GOLDEN / golden.vault).resolve(),
        tmp_path,
        HashEmbedder(),
        lambda item, current: MockChatBackend(script, item.id, current.search, current.find_chunks),
        **options,
    )


class FixedJudge:
    async def start(self, prompt, _scope, _session):
        assert "Question:" in prompt
        yield Final(text='{"answers_question": 5, "agrees_with_reference": 4}')

    def cancel(self) -> None:
        pass


def test_evaluate_answers_returns_every_metric_family(evaluated, tmp_path: Path) -> None:
    golden, *_ = evaluated
    session = fresh_session(tmp_path)
    result = asyncio.run(evaluate_answers(session, golden.items, limit=3, judge=FixedJudge()))
    assert [run.item_id for run in result.runs] == ["g01", "g02", "g03"]
    assert result.aggregate.items == 3 and result.aggregate.faithfulness == 1.0
    assert result.relevance_summary.scored == 3
    assert result.judge_summary.judged == 3 and result.judge_summary.answers_question == 5.0
    plain = asyncio.run(evaluate_answers(session, golden.items, limit=1))
    assert plain.judgements == [] and plain.judge_summary is None


def test_session_config_and_data_dir_environment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)
    session = fresh_session(tmp_path, model="some/model")
    saved = ConfigStore(session.settings.data_dir).load()
    assert saved.embedding_model == "some/model" and saved.vault_path == session.vault
    with session.activate():
        assert os.environ[DATA_DIR_ENV] == str(session.settings.data_dir)
    assert DATA_DIR_ENV not in os.environ


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need a privilege on Windows")
def test_models_directory_is_linked_into_the_session(tmp_path: Path) -> None:
    models = tmp_path / "models"
    models.mkdir()
    (models / "weights.bin").write_text("x")
    session = fresh_session(tmp_path / "run", models_from=models)
    assert (session.settings.data_dir / "models" / "weights.bin").read_text() == "x"


def test_claude_maker_shares_one_limiter_and_points_at_the_session_vault(
    tmp_path: Path,
) -> None:
    golden = load_golden(GOLDEN / "demo.yaml")
    session = fresh_session(tmp_path)
    maker = claude_backend_maker(Settings(data_dir=tmp_path / "data"))
    first, second = maker(golden.items[0], session), maker(golden.items[1], session)
    assert first.limiter is second.limiter
    assert first.vault() == session.vault

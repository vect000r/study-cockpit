import asyncio
from pathlib import Path

import pytest

from cockpit.citations.models import AnswerStatus, Reason
from cockpit.eval.answers import EvalSession, ItemRun
from cockpit.eval.golden import load_golden
from cockpit.eval.mock_backend import SEARCH_TOOL, MockChatBackend, load_script
from cockpit.index.embedder import HashEmbedder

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
    return golden, source, {run.item_id: run for run in runs}


def reasons(run: ItemRun) -> list[Reason]:
    assert run.result is not None
    return [dropped.reason for dropped in run.result.dropped]


def test_every_item_runs_through_the_chat_service(evaluated) -> None:
    golden, _source, runs = evaluated
    assert set(runs) == {item.id for item in golden.items}
    assert all(run.error is None and run.result is not None for run in runs.values())
    assert all(run.tools == [SEARCH_TOOL] for run in runs.values())


def test_clean_items_are_answered_without_drops(evaluated) -> None:
    golden, _source, runs = evaluated
    planted = {"g32", "g33", "g34", "g36", "g38"}
    for item in golden.items:
        if item.id in planted:
            continue
        run = runs[item.id]
        expected = AnswerStatus.answered if item.answerable else AnswerStatus.refused
        assert run.result.status == expected and reasons(run) == [], item.id


def test_planted_faults_show_up_in_the_verified_result(evaluated) -> None:
    _golden, _source, runs = evaluated
    assert reasons(runs["g33"]) == [Reason.not_found]
    assert reasons(runs["g34"]) == [Reason.not_found]
    assert reasons(runs["g36"]) == [Reason.no_citation]
    assert runs["g32"].result.status == AnswerStatus.refused
    assert runs["g38"].result.status == AnswerStatus.answered


def test_source_vault_is_left_untouched(evaluated) -> None:
    _golden, source, _runs = evaluated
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

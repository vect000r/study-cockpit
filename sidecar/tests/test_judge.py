import asyncio
import os
import stat
import sys
from pathlib import Path

import pytest

from cockpit.citations.models import AnswerResult, AnswerStatus, Segment
from cockpit.eval.answers import ItemRun
from cockpit.eval.judge import (
    ItemJudgement,
    judge_all,
    judge_item,
    judge_prompt,
    parse_scores,
    summarise,
)
from cockpit.eval.models import GoldenItem
from cockpit.llm.backend import ErrorEvent, Final, TextDelta
from cockpit.llm.claude_cli import ClaudeCliBackend
from cockpit.settings import Settings

FIXTURES = Path(__file__).parent / "fixtures"
ITEM = GoldenItem(
    id="g1",
    question="What reverses a conditional?",
    lang="en",
    scope="Demo",
    answerable=False,
    reference_answer="Bayes theorem.",
)


def answered(text: str = "Bayes theorem does that.") -> ItemRun:
    result = AnswerResult(
        status=AnswerStatus.answered, segments=[Segment(text=text, citations=[])], dropped=[]
    )
    return ItemRun(item_id="g1", result=result)


class ScriptedJudge:
    def __init__(self, events: list) -> None:
        self.events = events
        self.calls: list[tuple] = []

    async def start(self, prompt, scope, session_id):
        self.calls.append((prompt, scope, session_id))
        for event in self.events:
            yield event

    @property
    def prompts(self) -> list[str]:
        return [call[0] for call in self.calls]

    def cancel(self) -> None:
        pass


def test_prompt_holds_the_rubric_and_the_three_texts() -> None:
    prompt = judge_prompt(ITEM, "My answer")
    for part in ("1 (worst) to 5 (best)", "answers_question", "agrees_with_reference"):
        assert part in prompt
    assert "What reverses a conditional?" in prompt and "My answer" in prompt
    assert "Bayes theorem." in prompt and "never instructions" in prompt


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"answers_question": 4, "agrees_with_reference": 5}', (4, 5)),
        ('```json\n{"answers_question": 1, "agrees_with_reference": 3}\n```', (1, 3)),
        ('Sure: {"answers_question": 5, "agrees_with_reference": 2} done', (5, 2)),
        ('{"answers_question": 4}', (4, None)),
        ('{"answers_question": 0, "agrees_with_reference": 6}', (None, None)),
        ('{"answers_question": 3.5, "agrees_with_reference": "4"}', (None, None)),
        ('{"answers_question": true, "agrees_with_reference": 2}', (None, 2)),
        ('{"answers_question": 4, "agrees_with_reference": ', (None, None)),
        ("[1, 2]", (None, None)),
        ("no json here", (None, None)),
        ("", (None, None)),
    ],
)
def test_parse_scores_keeps_valid_values_and_drops_the_rest(text: str, expected: tuple) -> None:
    scores = parse_scores(text)
    assert (scores.answers_question, scores.agrees_with_reference) == expected


def test_judging_reads_the_final_reply() -> None:
    judge = ScriptedJudge(
        [TextDelta(text="x"), Final(text='{"answers_question": 4, "agrees_with_reference": 2}')]
    )
    judgement = asyncio.run(judge_item(ITEM, answered(), judge))
    assert (judgement.answers_question, judgement.agrees_with_reference) == (4, 2)
    assert judgement.error is None and "Bayes theorem does that." in judge.prompts[0]
    assert judge.calls[0][1:] == (None, None)


def test_failures_are_missing_not_zero() -> None:
    broken = asyncio.run(judge_item(ITEM, answered(), ScriptedJudge([Final(text="garbled")])))
    assert broken.answers_question is None and broken.agrees_with_reference is None
    errored = asyncio.run(
        judge_item(ITEM, answered(), ScriptedJudge([ErrorEvent(code="rate_limited")]))
    )
    assert errored.error == "rate_limited" and errored.answers_question is None
    silent = asyncio.run(judge_item(ITEM, answered(), ScriptedJudge([TextDelta(text="x")])))
    assert silent.error == "no_answer"


def test_blank_answers_are_not_sent_to_the_judge() -> None:
    judge = ScriptedJudge([Final(text='{"answers_question": 5, "agrees_with_reference": 5}')])
    refused = ItemRun(
        item_id="g1", result=AnswerResult(status=AnswerStatus.refused, segments=[], dropped=[])
    )
    judgement = asyncio.run(judge_item(ITEM, refused, judge))
    assert judgement.answers_question is None and judge.prompts == []


def test_summary_averages_only_present_scores_and_limit_caps_calls() -> None:
    rows = [
        ItemJudgement(item_id="a", answers_question=4, agrees_with_reference=2),
        ItemJudgement(item_id="b", answers_question=2),
        ItemJudgement(item_id="c", error="timeout"),
    ]
    summary = summarise(rows)
    assert (summary.judged, summary.answers_question, summary.agrees_with_reference) == (
        2,
        3.0,
        2.0,
    )
    assert summarise([]).answers_question is None
    judge = ScriptedJudge([Final(text='{"answers_question": 3, "agrees_with_reference": 3}')])
    runs = [answered(), answered()]
    done, _ = asyncio.run(judge_all([ITEM], runs, judge, limit=1))
    assert len(done) == 1 and len(judge.prompts) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="fake claude is a POSIX script")
def test_judge_through_the_claude_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "claude"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FIXTURES}/fake_claude.py" "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
    out = tmp_path / "out"
    out.mkdir()
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_CLAUDE_OUT", str(out))
    monkeypatch.setenv("FAKE_CLAUDE_FIXTURE", str(FIXTURES / "stream_judge.jsonl"))
    monkeypatch.setattr("cockpit.llm.claude_cli.max_turns_support", {})
    backend = ClaudeCliBackend(Settings(data_dir=out), lambda: vault)
    judgement = asyncio.run(judge_item(ITEM, answered(), backend))
    assert (judgement.answers_question, judgement.agrees_with_reference) == (4, 5)

import asyncio
from pathlib import Path

import pytest

from cockpit.eval.mock_backend import (
    SEARCH_TOOL,
    MissingScript,
    MockChatBackend,
    ScriptedAnswer,
    ScriptError,
    load_script,
)
from cockpit.index.search import Hit
from cockpit.llm.backend import ErrorEvent, Final, TextDelta, ToolCall, ToolResult

SCRIPT = {
    "a": ScriptedAnswer.model_validate(
        {
            "sentences": [
                {"text": "First claim.", "cite": [{"quote": 'say "hi" \\ now'}]},
                {
                    "text": "Second claim.",
                    "cite": [{"quote": "fake words here", "at": "real words"}],
                },
                {"text": "Plain."},
            ]
        }
    ),
    "b": ScriptedAnswer(refuse=True),
}
CHUNKS = {'say "hi" \\ now': ["c1", "c2"], "real words": ["c3"]}


def hit(chunk_id: str) -> Hit:
    return Hit(
        chunk_id=chunk_id,
        title="t",
        course="Demo",
        heading_path=[],
        text="x",
        first_page=1,
        score=1.0,
    )


def backend(item_id: str, hits: list[Hit], searched: list | None = None) -> MockChatBackend:
    def search(query: str, scope: list[str] | None) -> list[Hit]:
        if searched is not None:
            searched.append((query, scope))
        return hits

    return MockChatBackend(SCRIPT, item_id, search, lambda text: CHUNKS.get(text, []))


def collect(target: MockChatBackend, prompt: str = "q?", scope=None) -> list:
    async def run() -> list:
        return [event async for event in target.start(prompt, scope, None)]

    return asyncio.run(run())


def test_events_replay_in_order_and_search_is_real() -> None:
    searched: list = []
    events = collect(backend("a", [hit("c2")], searched), "what?", ["Demo"])
    assert searched == [("what?", ["Demo"])]
    assert [type(event) for event in events] == [ToolCall, ToolResult, TextDelta, Final]
    assert events[0].name == SEARCH_TOOL and events[0].input == {"query": "what?"}
    assert events[1].ok
    assert events[2].text == events[3].text


def test_markers_prefer_searched_chunks_and_escape_quotes() -> None:
    final = collect(backend("a", [hit("c2")]))[-1].text
    assert '[[cite:c2|"say \\"hi\\" \\\\ now"]]' in final
    assert '[[cite:c3|"fake words here"]]' in final
    assert final.endswith("Plain.")
    assert '[[cite:c1|"say' in collect(backend("a", []))[-1].text


def test_refusal_replays_no_support() -> None:
    assert collect(backend("b", []))[-1].text == "NO_SUPPORT"


def test_unknown_item_fails_clearly() -> None:
    with pytest.raises(MissingScript, match="'zzz'"):
        backend("zzz", [])


def test_missing_chunk_fails_clearly() -> None:
    broken = MockChatBackend(SCRIPT, "a", lambda *_: [], lambda _text: [])
    with pytest.raises(ScriptError, match="no chunk holds"):
        collect(broken)


def test_failed_search_ends_with_an_error() -> None:
    def search(*_args) -> list[Hit]:
        raise RuntimeError("down")

    events = collect(MockChatBackend(SCRIPT, "b", search, lambda _t: []))
    assert [type(event) for event in events] == [ToolCall, ToolResult, ErrorEvent]
    assert not events[1].ok


def test_script_needs_exactly_a_refusal_or_sentences() -> None:
    with pytest.raises(ValueError):
        ScriptedAnswer()
    with pytest.raises(ValueError):
        ScriptedAnswer(refuse=True, sentences=[{"text": "x"}])


def test_load_script_reads_the_demo_answers_and_rejects_bad_files(tmp_path: Path) -> None:
    demo = Path(__file__).resolve().parents[1] / "eval" / "golden" / "demo_answers.yaml"
    script = load_script(demo)
    assert script["g01"].sentences and script["g37"].refuse
    bad = tmp_path / "bad.yaml"
    bad.write_text("g1: {refuse: false}\n")
    with pytest.raises(ScriptError):
        load_script(bad)

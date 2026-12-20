from pathlib import Path

from cockpit.llm.backend import ErrorEvent, Final, TextDelta, ToolCall, ToolResult
from cockpit.llm.prompts import CITATION_RULES
from cockpit.llm.stream import StreamParser

FIXTURES = Path(__file__).parent / "fixtures"


def parse(name: str):
    parser = StreamParser()
    lines = (FIXTURES / name).read_text(encoding="utf-8").splitlines()
    return [event for line in lines for event in parser.feed(line)]


def test_answer_stream_maps_in_order_and_skips_noise() -> None:
    assert parse("stream_answer.jsonl") == [
        TextDelta(text="Ener"),
        ToolCall(name="mcp__cockpit__search", input={"query": "energia"}),
        ToolResult(name="mcp__cockpit__search", ok=True),
        TextDelta(text="gia."),
        Final(
            text="Energia.",
            session_id="s-1",
            usage={"input_tokens": 3, "output_tokens": 2},
        ),
    ]


def test_credits_required_becomes_usage_limit() -> None:
    assert parse("stream_credits.jsonl") == [ErrorEvent(code="usage_limit")]


def test_failed_tool_and_error_result() -> None:
    parser = StreamParser()
    parser.feed(
        '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"a","name":"n","input":{}}]}}'
    )
    failed = parser.feed(
        '{"type":"user","message":{"content":[{"type":"tool_result","tool_use_id":"a","is_error":true}]}}'
    )
    assert failed == [ToolResult(name="n", ok=False)]
    assert parser.feed('{"type":"result","is_error":true}') == [ErrorEvent(code="claude_failed")]
    assert parser.feed("[1]") == [] and parser.feed("") == []


def test_prompt_carries_the_citation_contract() -> None:
    assert "[[cite:" in CITATION_RULES and "NO_SUPPORT" in CITATION_RULES

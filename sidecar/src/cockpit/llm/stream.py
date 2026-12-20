import json
from typing import Any

from cockpit.llm.backend import ChatEvent, ErrorEvent, Final, TextDelta, ToolCall, ToolResult

CREDITS_REQUIRED = "credits_required"


def blocks_of(message: Any) -> list[dict[str, Any]]:
    content = message.get("content") if isinstance(message, dict) else None
    return [block for block in content or [] if isinstance(block, dict)]


class StreamParser:
    def __init__(self) -> None:
        self.tool_names: dict[str, str] = {}

    def feed(self, line: str) -> list[ChatEvent]:
        try:
            data = json.loads(line)
        except ValueError:
            return []
        if not isinstance(data, dict):
            return []
        kind = data.get("type")
        if kind == "stream_event":
            return self.delta(data.get("event"))
        if kind == "assistant":
            return self.tool_calls(data.get("message"))
        if kind == "user":
            return self.tool_results(data.get("message"))
        if kind == "result":
            return [self.final(data)]
        if kind == "rate_limit_event":
            return self.limit(data)
        return []

    def delta(self, event: Any) -> list[ChatEvent]:
        delta = event.get("delta") if isinstance(event, dict) else None
        if isinstance(delta, dict) and delta.get("type") == "text_delta" and delta.get("text"):
            return [TextDelta(text=str(delta["text"]))]
        return []

    def tool_calls(self, message: Any) -> list[ChatEvent]:
        events: list[ChatEvent] = []
        for block in blocks_of(message):
            if block.get("type") == "tool_use":
                name = str(block.get("name", ""))
                self.tool_names[str(block.get("id", ""))] = name
                tool_input = block.get("input")
                events.append(
                    ToolCall(name=name, input=tool_input if isinstance(tool_input, dict) else {})
                )
        return events

    def tool_results(self, message: Any) -> list[ChatEvent]:
        return [
            ToolResult(
                name=self.tool_names.get(str(block.get("tool_use_id", "")), ""),
                ok=not block.get("is_error", False),
            )
            for block in blocks_of(message)
            if block.get("type") == "tool_result"
        ]

    def limit(self, data: dict[str, Any]) -> list[ChatEvent]:
        info = data.get("rate_limit_info")
        codes = {data.get("errorCode"), info.get("errorCode") if isinstance(info, dict) else None}
        return [ErrorEvent(code="usage_limit")] if CREDITS_REQUIRED in codes else []

    def final(self, data: dict[str, Any]) -> ChatEvent:
        if data.get("is_error"):
            return ErrorEvent(code="claude_failed")
        usage = data.get("usage")
        return Final(
            text=str(data.get("result", "")),
            session_id=data.get("session_id"),
            usage=usage if isinstance(usage, dict) else {},
        )

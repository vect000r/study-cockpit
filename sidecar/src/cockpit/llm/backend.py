from collections.abc import AsyncIterator
from typing import Any, Literal, Protocol

from pydantic import BaseModel


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolCall(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    name: str
    input: dict[str, Any]


class ToolResult(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    name: str
    ok: bool


class Final(BaseModel):
    type: Literal["final"] = "final"
    text: str
    session_id: str | None = None
    usage: dict[str, Any] = {}


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    code: str


ChatEvent = TextDelta | ToolCall | ToolResult | Final | ErrorEvent


class ChatBackend(Protocol):
    def start(
        self, prompt: str, scope: list[str] | None, session_id: str | None
    ) -> AsyncIterator[ChatEvent]: ...

    def cancel(self) -> None: ...

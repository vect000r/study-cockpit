import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import yaml
from pydantic import BaseModel, ValidationError, model_validator

from cockpit.citations.parser import NO_SUPPORT
from cockpit.index.search import Hit
from cockpit.llm.backend import ChatEvent, ErrorEvent, Final, TextDelta, ToolCall, ToolResult

SEARCH_TOOL = "mcp__cockpit__search"

Searcher = Callable[[str, list[str] | None], list[Hit]]
Finder = Callable[[str], list[str]]


class ScriptError(Exception):
    pass


class MissingScript(ScriptError):
    def __init__(self, item_id: str) -> None:
        super().__init__(f"no scripted answer for item {item_id!r}")
        self.item_id = item_id


class ScriptMarker(BaseModel):
    quote: str
    at: str | None = None


class ScriptSentence(BaseModel):
    text: str
    cite: list[ScriptMarker] = []


class ScriptedAnswer(BaseModel):
    refuse: bool = False
    sentences: list[ScriptSentence] = []

    @model_validator(mode="after")
    def refusal_has_no_sentences(self) -> "ScriptedAnswer":
        if self.refuse == bool(self.sentences):
            raise ValueError("an answer is either a refusal or has sentences")
        return self


def load_script(path: str | Path) -> dict[str, ScriptedAnswer]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        return {
            str(item_id): ScriptedAnswer.model_validate(answer) for item_id, answer in raw.items()
        }
    except ValidationError as error:
        raise ScriptError(str(error)) from None


def escaped(quote: str) -> str:
    return quote.replace("\\", "\\\\").replace('"', '\\"')


class MockChatBackend:
    def __init__(
        self,
        script: dict[str, ScriptedAnswer],
        item_id: str,
        search: Searcher,
        find_chunks: Finder,
    ) -> None:
        if item_id not in script:
            raise MissingScript(item_id)
        self.item_id = item_id
        self.answer = script[item_id]
        self.search = search
        self.find_chunks = find_chunks
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def chunk_for(self, text: str, hit_ids: set[str]) -> str:
        found = self.find_chunks(text)
        if not found:
            raise ScriptError(f"{self.item_id}: no chunk holds {text!r}")
        return next((chunk_id for chunk_id in found if chunk_id in hit_ids), found[0])

    def marker(self, marker: ScriptMarker, hit_ids: set[str]) -> str:
        chunk_id = self.chunk_for(marker.at or marker.quote, hit_ids)
        return f'[[cite:{chunk_id}|"{escaped(marker.quote)}"]]'

    def render(self, hit_ids: set[str]) -> str:
        if self.answer.refuse:
            return NO_SUPPORT
        sentences = []
        for sentence in self.answer.sentences:
            markers = [self.marker(marker, hit_ids) for marker in sentence.cite]
            sentences.append(" ".join([sentence.text, *markers]))
        return " ".join(sentences)

    async def start(
        self, prompt: str, scope: list[str] | None, _session_id: str | None
    ) -> AsyncIterator[ChatEvent]:
        yield ToolCall(name=SEARCH_TOOL, input={"query": prompt})
        try:
            hits = await asyncio.to_thread(self.search, prompt, scope)
        except Exception:
            yield ToolResult(name=SEARCH_TOOL, ok=False)
            yield ErrorEvent(code="search_failed")
            return
        yield ToolResult(name=SEARCH_TOOL, ok=True)
        text = self.render({hit.chunk_id for hit in hits})
        yield TextDelta(text=text)
        yield Final(text=text)

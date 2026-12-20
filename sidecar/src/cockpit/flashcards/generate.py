import json
import re
from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from cockpit.citations.locate import locate
from cockpit.citations.models import Marker
from cockpit.citations.normalise import normalise
from cockpit.citations.verifier import check_marker
from cockpit.flashcards.models import CardSource, NewCard
from cockpit.index.models import Chunk
from cockpit.llm.backend import ChatBackend, ErrorEvent, Final
from cockpit.llm.prompts import repair_prompt

FENCE = re.compile(r"```(?:json)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)


class GenerationError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Origin(BaseModel):
    chunk_ids: list[str] | None = None
    doc_id: str | None = None
    pages: list[int] | None = None
    chat_id: str | None = None
    turn: int | None = Field(default=None, ge=1)


class GenerateRequest(BaseModel):
    course: str
    origin: Origin = Field(alias="from")
    count: int = Field(ge=1, le=30)
    style: Literal["basic", "cloze"] = "basic"


class Draft(BaseModel):
    front: str
    back: str
    chunk_id: str
    quote: str


class Proposal(Draft):
    page: int | None = None
    slug: str = ""
    title: str = ""
    duplicate: bool = False


class Rejected(Draft):
    reason: str


class Generated(BaseModel):
    proposals: list[Proposal]
    rejected: list[Rejected]


def extract_items(text: str) -> list[dict] | None:
    candidates = [match.group(1) for match in FENCE.finditer(text)] + [text]
    for candidate in candidates:
        try:
            value = json.loads(candidate.strip())
        except ValueError:
            continue
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return None


def drafts_of(items: list[dict]) -> list[Draft]:
    drafts: list[Draft] = []
    for item in items:
        try:
            drafts.append(Draft.model_validate(item))
        except ValidationError:
            continue
    return drafts


def normal_front(front: str) -> str:
    return " ".join(normalise(front)[0].casefold().split())


def source_of(draft: Draft, chunk: Chunk, documents: Mapping[str, tuple[str, str]]) -> Proposal:
    slug, title = documents.get(chunk.doc_id, ("", ""))
    places = locate(chunk, draft.quote)
    page = next((place.page for place in places if place.page is not None), None)
    return Proposal(**draft.model_dump(), page=page, slug=slug, title=title)


def verify(
    drafts: list[Draft],
    chunks: Mapping[str, Chunk],
    course: str,
    documents: Mapping[str, tuple[str, str]],
    known_fronts: set[str],
) -> Generated:
    proposals: list[Proposal] = []
    rejected: list[Rejected] = []
    seen = set(known_fronts)
    allowed = {chunk_id for chunk_id, chunk in chunks.items() if chunk.course == course}
    for draft in drafts:
        check = check_marker(Marker(chunk_id=draft.chunk_id, quote=draft.quote), chunks, allowed)
        if not check.ok:
            rejected.append(Rejected(**draft.model_dump(), reason=check.reason.value))
            continue
        proposal = source_of(draft, chunks[draft.chunk_id], documents)
        front = normal_front(draft.front)
        proposal.duplicate = front in seen
        seen.add(front)
        proposals.append(proposal)
    return Generated(proposals=proposals, rejected=rejected)


async def reply_of(backend: ChatBackend, prompt: str, scope: list[str]) -> str:
    text: str | None = None
    async for event in backend.start(prompt, scope, None):
        if isinstance(event, ErrorEvent):
            raise GenerationError(event.code)
        if isinstance(event, Final):
            text = event.text
    if text is None:
        raise GenerationError("claude_failed")
    return text


async def draft_cards(backend: ChatBackend, prompt: str, course: str) -> list[Draft]:
    reply = await reply_of(backend, prompt, [course])
    items = extract_items(reply)
    if items is None:
        reply = await reply_of(backend, repair_prompt(reply), [course])
        items = extract_items(reply)
    if items is None:
        raise GenerationError("bad_model_output")
    return drafts_of(items)


class Edited(Draft):
    page: int | None = None


def accept_card(
    edited: Edited,
    chunks: Mapping[str, Chunk],
    course: str,
    documents: Mapping[str, tuple[str, str]],
) -> tuple[NewCard | None, Rejected | None]:
    allowed = {chunk_id for chunk_id, chunk in chunks.items() if chunk.course == course}
    check = check_marker(Marker(chunk_id=edited.chunk_id, quote=edited.quote), chunks, allowed)
    if not check.ok:
        fields = edited.model_dump(include=set(Draft.model_fields))
        return None, Rejected(**fields, reason=check.reason.value)
    places = locate(chunks[edited.chunk_id], edited.quote)
    page = next((place.page for place in places if place.page is not None), edited.page or 1)
    slug, title = documents.get(chunks[edited.chunk_id].doc_id, ("", ""))
    try:
        source = CardSource(slug=slug, title=title, page=page, quote=edited.quote)
    except ValidationError:
        return None, Rejected(
            **edited.model_dump(include=set(Draft.model_fields)), reason="bad_source"
        )
    return NewCard(front=edited.front, back=edited.back, source=source), None

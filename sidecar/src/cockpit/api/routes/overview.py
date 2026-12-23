import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from cockpit import secrets
from cockpit.anki.sync import load_state
from cockpit.api.routes.courses import vault_of
from cockpit.api.routes.repos import cache_of, course_deadlines, find_course
from cockpit.api.routes.sources import Source, course_sources
from cockpit.flashcards.store import CardStore
from cockpit.integrations.gcal.deadlines import Deadline
from cockpit.integrations.gcal.tokens import GoogleError
from cockpit.integrations.github.repos import RepoEntry, linked_status, with_deadlines
from cockpit.vault.paths import safe_join

router = APIRouter()
RECENT = 5
UPCOMING = 3


class SourcesPart(BaseModel):
    count: int = 0
    recent: list[Source] = []
    error: str | None = None


class ChatEntry(BaseModel):
    title: str
    date: str
    path: str


class ChatsPart(BaseModel):
    recent: list[ChatEntry] = []
    error: str | None = None


class CardsPart(BaseModel):
    total: int = 0
    decks: dict[str, int] = {}
    synced_at: str | None = None
    error: str | None = None


class DeadlinesPart(BaseModel):
    next: list[Deadline] = []
    error: str | None = None


class ReposPart(BaseModel):
    entries: list[RepoEntry] = []
    error: str | None = None


class Overview(BaseModel):
    course: str
    title: str
    sources: SourcesPart
    chats: ChatsPart
    cards: CardsPart
    deadlines: DeadlinesPart
    repos: ReposPart


def error_code(error: Exception) -> str:
    code = getattr(error, "code", None)
    return code if isinstance(code, str) else "failed"


async def guarded[Result](
    part: Callable[[], Awaitable[Result]], empty: Callable[[str], Result]
) -> Result:
    try:
        return await part()
    except Exception as error:
        return empty(error_code(error))


def chat_entry(path: Path, vault: Path) -> ChatEntry:
    day, _, topic = path.stem[:10], path.stem[10:11], path.stem[11:]
    return ChatEntry(
        title=topic.replace("-", " ") or "chat",
        date=day,
        path=path.relative_to(vault).as_posix(),
    )


def recent_chats(vault: Path, courses_dir: str, course: str) -> ChatsPart:
    folder = safe_join(safe_join(vault, courses_dir), course) / "Chats"
    files = sorted(folder.glob("*.md"), key=lambda path: path.stem, reverse=True)
    return ChatsPart(recent=[chat_entry(path, vault) for path in files[:RECENT]])


async def upcoming_deadlines(request: Request, course_name: str) -> DeadlinesPart:
    found = find_course(request, course_name)[0]
    try:
        if not request.app.state.google.connected():
            return DeadlinesPart()
        rows = await request.app.state.deadlines.upcoming([found], found.name)
    except secrets.SecretsUnavailable:
        return DeadlinesPart()
    except GoogleError as error:
        return DeadlinesPart(error=error.code)
    return DeadlinesPart(next=rows[:UPCOMING])


@router.get("/overview")
async def overview(course: str, request: Request) -> Overview:
    found = find_course(request, course)[0]
    vault, courses_dir = vault_of(request)
    root = safe_join(vault, courses_dir)

    async def sources() -> SourcesPart:
        items = await run_in_threadpool(course_sources, root, course)
        latest = sorted(items, key=lambda item: item.ingested_at, reverse=True)
        return SourcesPart(count=len(items), recent=latest[:RECENT])

    async def chats() -> ChatsPart:
        return await run_in_threadpool(recent_chats, vault, courses_dir, course)

    async def cards() -> CardsPart:
        listed = await run_in_threadpool(CardStore(vault, courses_dir).list, course)
        decks = Counter(card.deck for card in listed)
        synced = load_state(request.app.state.settings.data_dir).get(course)
        return CardsPart(total=len(listed), decks=dict(decks), synced_at=synced)

    async def deadlines() -> DeadlinesPart:
        return await upcoming_deadlines(request, course)

    async def repos() -> ReposPart:
        if not found.repos:
            return ReposPart()
        entries = await run_in_threadpool(linked_status, found.repos, cache_of(request))
        rows = await course_deadlines(request, found)
        today = datetime.now().astimezone().date()
        return ReposPart(entries=with_deadlines(entries, rows, today))

    # The parts are independent; load them concurrently so one slow part
    # (calendar, GitHub) does not add up with the others.
    parts = await asyncio.gather(
        guarded(sources, lambda code: SourcesPart(error=code)),
        guarded(chats, lambda code: ChatsPart(error=code)),
        guarded(cards, lambda code: CardsPart(error=code)),
        guarded(deadlines, lambda code: DeadlinesPart(error=code)),
        guarded(repos, lambda code: ReposPart(error=code)),
    )
    return Overview(
        course=course,
        title=found.title,
        sources=parts[0],
        chats=parts[1],
        cards=parts[2],
        deadlines=parts[3],
        repos=parts[4],
    )

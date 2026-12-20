import asyncio
import json
import threading
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from cockpit.chat.models import ChatRecord, ChatRequest
from cockpit.chat.state import ChatStore
from cockpit.chat.transcript import append_turn, chat_path, link_target, render_turn
from cockpit.citations.models import AnswerResult
from cockpit.citations.parser import parse_answer
from cockpit.citations.policy import apply_policy
from cockpit.index.models import Chunk, Span
from cockpit.index.schema import quote
from cockpit.index.service import IndexService
from cockpit.llm.backend import ChatBackend, ErrorEvent, Final, TextDelta, ToolCall
from cockpit.vault.courses import list_courses

MAX_CITED_CHUNKS = 100

SseEvent = tuple[str, dict[str, Any]]


class ChatBusy(Exception):
    pass


class UnknownChat(Exception):
    pass


@dataclass
class Turn:
    request: ChatRequest
    chat_id: str
    record: ChatRecord | None
    backend: ChatBackend
    vault: Path
    courses_dir: str

    @property
    def scope(self) -> list[str] | None:
        if self.request.search_everything:
            return None
        return [str(self.request.course)]


class ChatService:
    def __init__(
        self,
        index: IndexService,
        backend_factory: Callable[[], ChatBackend],
        chats: ChatStore,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.index = index
        self.backend_factory = backend_factory
        self.chats = chats
        self.today = today
        self.active: dict[str, ChatBackend] = {}
        self.lock = threading.Lock()

    def begin(self, request: ChatRequest) -> Turn:
        vault, config = self.index.vault()
        known = {course.name for course in list_courses(vault, config.courses_dir)}
        if not request.search_everything and request.course not in known:
            raise ValueError("Pick a known course or search everything")
        record = self.chats.get(request.chat_id) if request.chat_id else None
        if request.chat_id and record is None:
            raise UnknownChat(request.chat_id)
        chat_id = request.chat_id or uuid.uuid4().hex
        with self.lock:
            if chat_id in self.active:
                raise ChatBusy(chat_id)
            backend = self.backend_factory()
            self.active[chat_id] = backend
        return Turn(request, chat_id, record, backend, vault, config.courses_dir)

    def cancel(self, chat_id: str) -> bool:
        backend = self.active.get(chat_id)
        if backend is None:
            return False
        backend.cancel()
        return True

    def load(self, chunk_ids: list[str]) -> tuple[dict[str, Chunk], dict[str, str], dict[str, str]]:
        store, _, _ = self.index.open()
        table = store.table("chunks")
        if table is None or not chunk_ids:
            return {}, {}, {}
        listed = ", ".join(quote(chunk_id) for chunk_id in chunk_ids[:MAX_CITED_CHUNKS])
        rows = table.search().where(f"chunk_id IN ({listed})").limit(MAX_CITED_CHUNKS).to_list()
        chunks = {
            row["chunk_id"]: Chunk(
                chunk_id=row["chunk_id"],
                doc_id=row["doc_id"],
                course=row["course"],
                text=row["text"],
                embed_text="",
                heading_path=list(row["heading_path"]),
                spans=[Span(**span) for span in json.loads(row["spans_json"])],
            )
            for row in rows
        }
        documents = ", ".join(quote(chunk.doc_id) for chunk in chunks.values())
        paths: dict[str, str] = {}
        titles: dict[str, str] = {}
        if chunks:
            found = store.table("documents").search().where(f"doc_id IN ({documents})").to_list()
            paths = {row["doc_id"]: link_target(row["path"]) for row in found}
            titles = {row["doc_id"]: row["title"] for row in found}
        return (
            chunks,
            {cid: paths.get(chunk.doc_id, cid) for cid, chunk in chunks.items()},
            {cid: titles.get(chunk.doc_id, "") for cid, chunk in chunks.items()},
        )

    def verify(self, reply: str, scope: list[str] | None) -> tuple[AnswerResult, dict[str, str]]:
        parsed = parse_answer(reply)
        wanted = {m.chunk_id for sentence in parsed.sentences for m in sentence.markers}
        chunks, targets, titles = self.load(sorted(wanted))
        allowed = None
        if scope is not None:
            allowed = {cid for cid, chunk in chunks.items() if chunk.course in scope}
        result = apply_policy(parsed, chunks, allowed)
        for segment in result.segments:
            for citation in segment.citations:
                citation.title = titles.get(citation.chunk_id, "")
        return result, targets

    def save(self, turn: Turn, final: Final, result: AnswerResult, targets: dict[str, str]) -> None:
        if turn.record is not None:
            path = turn.vault / turn.record.transcript
        else:
            course = None if turn.request.search_everything else turn.request.course
            path = chat_path(
                turn.vault, turn.courses_dir, course, self.today(), turn.request.message
            )
        append_turn(path, turn.chat_id, render_turn(turn.request.message, result, targets))
        previous = turn.record.session_id if turn.record else None
        self.chats.put(
            turn.chat_id,
            ChatRecord(
                session_id=final.session_id or previous,
                transcript=path.relative_to(turn.vault).as_posix(),
                course=None if turn.request.search_everything else turn.request.course,
            ),
        )

    def release(self, turn: Turn) -> None:
        with self.lock:
            if self.active.get(turn.chat_id) is turn.backend:
                del self.active[turn.chat_id]

    async def stream(self, turn: Turn) -> AsyncIterator[SseEvent]:
        finished = False
        try:
            yield "progress", {"kind": "started", "chat_id": turn.chat_id}
            session = turn.record.session_id if turn.record else None
            final: Final | None = None
            drafting = False
            async for event in turn.backend.start(turn.request.message, turn.scope, session):
                if isinstance(event, TextDelta):
                    if not drafting:
                        yield "progress", {"kind": "drafting"}
                    drafting = True
                    continue
                drafting = False
                if isinstance(event, ToolCall):
                    yield "progress", {"kind": "tool", "name": event.name}
                elif isinstance(event, Final):
                    final = event
                elif isinstance(event, ErrorEvent):
                    finished = True
                    yield "error", {"code": event.code}
                    return
            finished = True
            if final is None:
                yield "error", {"code": "no_answer"}
                return
            try:
                result, targets = await asyncio.to_thread(self.verify, final.text, turn.scope)
                await asyncio.to_thread(self.save, turn, final, result, targets)
            except Exception:
                yield "error", {"code": "internal"}
                return
            yield "answer", {"chat_id": turn.chat_id, "result": result.model_dump(mode="json")}
        finally:
            if not finished:
                threading.Thread(target=turn.backend.cancel, daemon=True).start()
            self.release(turn)

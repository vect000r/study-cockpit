import asyncio
from pathlib import Path

import pytest

from chat_fakes import FakeBackend, answer_events, cited, indexed_app
from cockpit.chat.models import ChatRecord, ChatRequest
from cockpit.chat.service import ChatBusy
from cockpit.chat.state import ChatStore
from cockpit.llm.backend import ErrorEvent, TextDelta


async def run(service, request: ChatRequest) -> list[tuple[str, dict]]:
    return [event async for event in service.stream(service.begin(request))]


def ask(**fields) -> ChatRequest:
    return ChatRequest(**{"course": "Chemia", "message": "Co robi HCl?", **fields})


def test_answered_refused_and_error_paths(tmp_path: Path) -> None:
    backend = FakeBackend([])
    app, _, _, chunk_id = indexed_app(tmp_path, backend)
    service = app.state.chat
    backend.events = answer_events(cited(chunk_id))
    assert asyncio.run(run(service, ask()))[-1][1]["result"]["status"] == "answered"
    backend.events = answer_events("NO_SUPPORT")
    assert asyncio.run(run(service, ask()))[-1][1]["result"]["status"] == "refused"
    backend.events = [TextDelta(text="a"), ErrorEvent(code="usage_limit")]
    assert asyncio.run(run(service, ask()))[-1] == ("error", {"code": "usage_limit"})
    backend.events = [TextDelta(text="a")]
    assert asyncio.run(run(service, ask()))[-1] == ("error", {"code": "no_answer"})


def test_out_of_scope_citation_is_dropped(tmp_path: Path) -> None:
    backend = FakeBackend([])
    app, _, _, chunk_id = indexed_app(tmp_path, backend)
    backend.events = answer_events(cited(chunk_id))
    result = asyncio.run(run(app.state.chat, ask(course="Fizyka")))[-1][1]["result"]
    assert result["status"] == "refused" and result["dropped"][0]["reason"] == "out_of_scope"


def test_follow_up_resumes_the_stored_session(tmp_path: Path) -> None:
    backend = FakeBackend([])
    app, _, _, chunk_id = indexed_app(tmp_path, backend)
    backend.events = answer_events(cited(chunk_id), session="s-42")
    first = asyncio.run(run(app.state.chat, ask()))
    chat_id = first[-1][1]["chat_id"]
    asyncio.run(run(app.state.chat, ask(chat_id=chat_id, message="A dalej?")))
    assert backend.calls[0][2] is None and backend.calls[1][2] == "s-42"
    assert backend.calls[1][1] == ["Chemia"]


def test_second_turn_of_the_same_chat_is_busy_and_cancel_stops_it(tmp_path: Path) -> None:
    async def scenario() -> list:
        gate = asyncio.Event()
        gate.set()
        backend = FakeBackend(answer_events("NO_SUPPORT"), gate)
        app, _, _, _ = await asyncio.to_thread(indexed_app, tmp_path, backend)
        service = app.state.chat
        first = await run(service, ask())
        chat_id = first[-1][1]["chat_id"]
        gate.clear()
        turn = service.begin(ask(chat_id=chat_id))
        stream = service.stream(turn)
        await anext(stream)
        await anext(stream)
        with pytest.raises(ChatBusy):
            service.begin(ask(chat_id=chat_id))
        assert service.cancel(chat_id)
        return [event async for event in stream]

    assert asyncio.run(scenario())[-1] == ("error", {"code": "cancelled"})


def test_a_turn_that_never_streams_frees_its_slot_on_release(tmp_path: Path) -> None:
    backend = FakeBackend([])
    app, _, _, _ = indexed_app(tmp_path, backend)
    service = app.state.chat
    backend.events = answer_events("NO_SUPPORT")
    chat_id = asyncio.run(run(service, ask()))[-1][1]["chat_id"]
    turn = service.begin(ask(chat_id=chat_id))
    with pytest.raises(ChatBusy):
        service.begin(ask(chat_id=chat_id))
    service.release(turn)
    service.release(turn)
    assert service.begin(ask(chat_id=chat_id)).chat_id == chat_id


def test_a_dropped_client_cancels_the_backend_and_frees_the_slot(tmp_path: Path) -> None:
    async def scenario() -> tuple[FakeBackend, dict]:
        gate = asyncio.Event()
        backend = FakeBackend(answer_events("NO_SUPPORT"), gate)
        app, _, _, _ = await asyncio.to_thread(indexed_app, tmp_path, backend)
        service = app.state.chat
        turn = service.begin(ask())
        stream = service.stream(turn)
        await anext(stream)
        await anext(stream)
        await stream.aclose()
        for _ in range(50):
            if backend.cancelled:
                break
            await asyncio.sleep(0.02)
        return backend, dict(service.active)

    backend, active = asyncio.run(scenario())
    assert backend.cancelled and active == {}


def test_a_failing_save_becomes_an_error_event_and_frees_the_slot(tmp_path: Path) -> None:
    backend = FakeBackend([])
    app, _, _, chunk_id = indexed_app(tmp_path, backend)
    service = app.state.chat

    def broken(*_args: object) -> None:
        raise OSError("disk full")

    service.save = broken
    backend.events = answer_events(cited(chunk_id))
    assert asyncio.run(run(service, ask()))[-1] == ("error", {"code": "internal"})
    assert service.active == {}


def test_a_corrupt_chat_file_is_backed_up_not_overwritten(tmp_path: Path) -> None:
    store = ChatStore(tmp_path)
    (tmp_path / "chats.json").write_text("{not json", encoding="utf-8")
    store.put("a" * 32, ChatRecord(session_id="s", transcript="Chats/x.md", course=None))
    backups = list(tmp_path.glob("chats.corrupt-*.json"))
    assert len(backups) == 1 and backups[0].read_text(encoding="utf-8") == "{not json"
    assert store.get("a" * 32) is not None

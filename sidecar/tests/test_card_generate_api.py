import json
from pathlib import Path

import pytest

from chat_fakes import AUTH, indexed_app
from cockpit.chat.models import ChatRecord
from cockpit.chat.state import ChatStore
from cockpit.flashcards.material import ChunkSource, turn_text
from cockpit.llm.backend import ErrorEvent, Final, TextDelta
from test_stream import parse


class SequenceBackend:
    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.calls: list[tuple] = []

    async def start(self, prompt, scope, session_id):
        self.calls.append((prompt, scope, session_id))
        reply = self.replies.pop(0)
        if isinstance(reply, ErrorEvent):
            yield reply
            return
        yield TextDelta(text="x")
        yield Final(text=reply)

    def cancel(self) -> None:
        pass


def fixture_reply(chunk_id: str) -> str:
    final = next(event for event in parse("stream_cards.jsonl") if isinstance(event, Final))
    return final.text.replace("CHUNK_ID", chunk_id)


def setup(tmp_path: Path, *replies):
    backend = SequenceBackend(*replies)
    app, api, vault, chunk_id = indexed_app(tmp_path, backend)
    if replies and replies[0] == "FIXTURE":
        backend.replies[0] = fixture_reply(chunk_id)
    return backend, app, api, vault, chunk_id


def generate(api, source: dict, count: int = 5, style: str = "basic"):
    body = {"course": "Chemia", "from": source, "count": count, "style": style}
    return api.post("/cards/generate", headers=AUTH, json=body)


def test_invented_quote_is_rejected_and_nothing_is_written(tmp_path: Path) -> None:
    backend, _app, api, vault, chunk_id = setup(tmp_path, "FIXTURE")
    response = generate(api, {"chunk_ids": [chunk_id]})
    data = response.json()
    assert response.status_code == 200
    assert len(data["proposals"]) == 4 and len(data["rejected"]) == 1
    assert data["rejected"][0]["reason"] == "not_found"
    assert {item["page"] for item in data["proposals"]} == {1}
    assert data["proposals"][0]["slug"] == "Kwasy" and not any(
        item["duplicate"] for item in data["proposals"]
    )
    assert chunk_id in backend.calls[0][0] and backend.calls[0][1] == ["Chemia"]
    assert not (vault / "Courses" / "Chemia" / "Flashcards").exists()


def test_document_source_sends_every_chunk_of_the_document(tmp_path: Path) -> None:
    backend, app, api, _vault, chunk_id = setup(tmp_path, "FIXTURE")
    store = app.state.index.open()[0]
    doc_id = ChunkSource(store).by_ids([chunk_id])[chunk_id].doc_id
    assert generate(api, {"doc_id": doc_id, "pages": [1]}, count=2).status_code == 200
    assert chunk_id in backend.calls[0][0] and "at most 2 cards" in backend.calls[0][0]
    far = generate(api, {"doc_id": doc_id, "pages": [99]})
    assert far.status_code == 422 and far.json()["error"]["code"] == "no_material"


def test_other_course_material_is_refused(tmp_path: Path) -> None:
    _backend, _app, api, _vault, chunk_id = setup(tmp_path, "FIXTURE")
    body = {"course": "Fizyka", "from": {"chunk_ids": [chunk_id]}, "count": 3, "style": "basic"}
    response = api.post("/cards/generate", headers=AUTH, json=body)
    assert response.status_code == 422 and response.json()["error"]["code"] == "no_material"


def test_duplicates_are_flagged_against_the_course_and_each_other(tmp_path: Path) -> None:
    reply = json.dumps(
        [
            {
                "front": "Czym jest  SÓL?",
                "back": "b",
                "chunk_id": "ID",
                "quote": "z zasadą i tworzy sól",
            },
            {"front": "czym jest sól?", "back": "b", "chunk_id": "ID", "quote": "i tworzy sól"},
            {"front": "Nowe", "back": "b", "chunk_id": "ID", "quote": "reaguje z zasadą"},
        ]
    )
    backend, _app, api, _vault, chunk_id = setup(tmp_path, "x")
    backend.replies[0] = "```json\n" + reply.replace("ID", chunk_id) + "\n```"
    api.post(
        "/cards",
        headers=AUTH,
        json={"course": "Chemia", "deck": "Kwasy", "cards": [{"front": "Nowe", "back": "x"}]},
    )
    data = generate(api, {"chunk_ids": [chunk_id]}, count=3).json()
    assert [item["duplicate"] for item in data["proposals"]] == [False, True, True]


def test_one_repair_attempt_is_made(tmp_path: Path) -> None:
    backend, _app, api, _vault, chunk_id = setup(tmp_path, "nonsense", "FIXTURE")
    backend.replies[1] = fixture_reply(chunk_id)
    assert len(generate(api, {"chunk_ids": [chunk_id]}).json()["proposals"]) == 4
    assert len(backend.calls) == 2 and "nonsense" in backend.calls[1][0]


@pytest.mark.parametrize(
    ("code", "status"), [("rate_limited", 429), ("not_signed_in", 502), ("timeout", 502)]
)
def test_backend_errors_surface_as_codes(tmp_path: Path, code: str, status: int) -> None:
    _backend, _app, api, _vault, chunk_id = setup(tmp_path, ErrorEvent(code=code))
    response = generate(api, {"chunk_ids": [chunk_id]})
    assert response.status_code == status and response.json()["error"]["code"] == code


def test_accept_writes_valid_cards_with_source_lines(tmp_path: Path) -> None:
    _backend, _app, api, vault, chunk_id = setup(tmp_path, "FIXTURE")
    proposals = generate(api, {"chunk_ids": [chunk_id]}).json()["proposals"]
    proposals[0].update(slug="evil", title="Evil")
    response = api.post(
        "/cards/accept",
        headers=AUTH,
        json={"course": "Chemia", "deck": "Kwasy", "proposals": proposals},
    )
    assert response.status_code == 201
    data = response.json()
    assert len(data["added"]) == 4 and data["rejected"] == []
    deck = (vault / "Courses" / "Chemia" / "Flashcards" / "Kwasy.md").read_text("utf-8")
    assert deck.count("Source: [[Sources/Kwasy#page=1|Kwasy p. 1]]") == 4
    assert api.get("/cards?course=Chemia", headers=AUTH).json()[0]["source"]["title"] == "Kwasy"


def test_edited_quote_is_verified_again(tmp_path: Path) -> None:
    _backend, _app, api, vault, chunk_id = setup(tmp_path, "FIXTURE")
    good, other = generate(api, {"chunk_ids": [chunk_id]}).json()["proposals"][:2]
    good["quote"] = "Kwas solny nigdy nie reaguje"
    other["front"] = "Poprawione pytanie"
    other["quote"] = "solny reaguje z zasadą"
    other["page"] = None
    unknown = {**other, "chunk_id": "nie-ma-takiego"}
    response = api.post(
        "/cards/accept",
        headers=AUTH,
        json={"course": "Chemia", "deck": "Kwasy", "proposals": [good, other, unknown]},
    )
    data = response.json()
    assert [card["front"] for card in data["added"]] == ["Poprawione pytanie"]
    assert data["added"][0]["source"]["quote"] == "solny reaguje z zasadą"
    assert [item["reason"] for item in data["rejected"]] == ["not_found", "unknown_chunk"]
    deck = (vault / "Courses" / "Chemia" / "Flashcards" / "Kwasy.md").read_text("utf-8")
    assert deck.count("Source:") == 1


def test_accept_with_nothing_valid_writes_no_deck(tmp_path: Path) -> None:
    _backend, _app, api, vault, chunk_id = setup(tmp_path, "FIXTURE")
    bad = {"front": "q", "back": "a", "chunk_id": chunk_id, "quote": "wymyślony cytat tutaj"}
    response = api.post(
        "/cards/accept",
        headers=AUTH,
        json={"course": "Chemia", "deck": "Kwasy", "proposals": [bad]},
    )
    assert response.json()["added"] == [] and len(response.json()["rejected"]) == 1
    assert not (vault / "Courses" / "Chemia" / "Flashcards").exists()


def test_turn_text_picks_the_numbered_turn() -> None:
    transcript = (
        "---\nchat_id: x\n---\n**Question**\n\nA?\n\n**Answer**\n\n1\n\n**Question**\n\nB?\n"
    )
    assert "B?" in turn_text(transcript, 2) and "A?" not in turn_text(transcript, 2)
    assert turn_text(transcript, 3) is None


def test_chat_turn_source_uses_the_transcript_and_search_tools(tmp_path: Path) -> None:
    backend, app, api, vault, _chunk_id = setup(tmp_path, "FIXTURE")
    note = vault / "Courses" / "Chemia" / "Chats" / "rozmowa.md"
    note.parent.mkdir(parents=True)
    note.write_text("---\nchat_id: c1\n---\n**Question**\n\nCo robi HCl?\n", encoding="utf-8")
    record = ChatRecord(transcript="Courses/Chemia/Chats/rozmowa.md", course="Chemia")
    ChatStore(app.state.settings.data_dir).put("c1", record)
    assert generate(api, {"chat_id": "c1", "turn": 1}).status_code == 200
    assert "Co robi HCl?" in backend.calls[0][0] and "mcp__cockpit__search" in backend.calls[0][0]
    assert generate(api, {"chat_id": "c1", "turn": 2}).status_code == 422
    assert generate(api, {"chat_id": "nope", "turn": 1}).status_code == 422


def test_accept_rejects_unknown_course_bad_deck_and_empty_front(tmp_path: Path) -> None:
    _backend, _app, api, vault, chunk_id = setup(tmp_path, "FIXTURE")
    good = {"front": "q", "back": "a", "chunk_id": chunk_id, "quote": "Kwas solny reaguje z zasadą"}

    def accept(course: str, deck: str, proposal: dict):
        body = {"course": course, "deck": deck, "proposals": [proposal]}
        return api.post("/cards/accept", headers=AUTH, json=body)

    assert accept("Nope", "Kwasy", good).status_code == 404
    assert accept("Chemia", "../Kwasy", good).status_code == 422
    assert accept("Chemia", "Kwasy", {**good, "front": "  "}).status_code == 422
    assert not (vault / "Courses" / "Chemia" / "Flashcards").exists()

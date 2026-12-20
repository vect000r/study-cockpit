import json
from pathlib import Path

from chat_fakes import AUTH, FakeBackend, answer_events, cited, indexed_app


def read_events(response) -> list[tuple[str, dict]]:
    events = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def test_stream_ends_with_located_answer_and_transcript_links(tmp_path: Path) -> None:
    backend = FakeBackend([])
    _app, api, vault, chunk_id = indexed_app(tmp_path, backend)
    backend.events = answer_events(cited(chunk_id) + " Zmyślone zdanie bez źródła.")
    response = api.post("/chat", headers=AUTH, json={"course": "Chemia", "message": "Co robi HCl?"})
    events = read_events(response)
    assert events[0][1]["kind"] == "started" and events[1] == ("progress", {"kind": "drafting"})
    name, data = events[-1]
    assert name == "answer" and data["result"]["status"] == "answered"
    citation = data["result"]["segments"][0]["citations"][0]
    assert citation["locations"][0]["page"] == 1 and citation["title"] == "Kwasy"
    assert [item["reason"] for item in data["result"]["dropped"]] == ["no_citation"]
    transcript = next((vault / "Courses" / "Chemia" / "Chats").glob("*.md")).read_text("utf-8")
    assert "[[Sources/Kwasy#page=1|p. 1]]" in transcript and "> Kwas solny reaguje" in transcript
    assert "> [!note]- Dropped" in transcript


def test_bad_requests(tmp_path: Path) -> None:
    _app, api, _, _ = indexed_app(tmp_path, FakeBackend([]))
    nope = api.post("/chat", headers=AUTH, json={"course": "Nope", "message": "x"})
    assert nope.status_code == 422
    missing = api.post(
        "/chat", headers=AUTH, json={"course": "Chemia", "message": "x", "chat_id": "a" * 32}
    )
    assert missing.status_code == 404
    assert api.post("/chat/zzz/cancel", headers=AUTH).status_code == 404

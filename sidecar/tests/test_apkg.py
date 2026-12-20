import json
import sqlite3
import zipfile
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from cockpit.anki.apkg import build_package
from cockpit.anki.connect import ANKI_URL
from cockpit.api.app import create_app
from cockpit.flashcards.models import CardRecord, NewCard
from cockpit.flashcards.store import CardStore
from cockpit.settings import Settings
from conftest import PORT, TOKEN


def record(card_id: str, front: str, deck: str = "Deck") -> CardRecord:
    return CardRecord(id=card_id, course="Fizyka", deck=deck, front=front, back="A", source=None)


def read_package(path: Path, tmp_path: Path) -> tuple[list[str], list[int], list[str]]:
    with zipfile.ZipFile(path) as archive:
        archive.extract("collection.anki2", tmp_path)
    database = sqlite3.connect(tmp_path / "collection.anki2")
    guids = [row[0] for row in database.execute("select guid from notes order by guid")]
    model_ids = [
        int(key) for key in json.loads(database.execute("select models from col").fetchone()[0])
    ]
    decks = json.loads(database.execute("select decks from col").fetchone()[0])
    database.close()
    return guids, model_ids, sorted(deck["name"] for deck in decks.values())


def test_package_has_one_note_per_card_with_cockpit_ids_as_guids(tmp_path: Path) -> None:
    target = tmp_path / "out.apkg"
    cards = [record("sc-1", "Q1"), record("sc-2", "Q2", "Other"), record("sc-3", "Q3")]
    assert build_package("Fizyka", [*cards, record("", "no id")], target) == 3
    guids, _, decks = read_package(target, tmp_path)
    assert guids == ["sc-1", "sc-2", "sc-3"]
    assert "Study Cockpit::Fizyka::Deck" in decks and "Study Cockpit::Fizyka::Other" in decks


def test_ids_are_stable_across_exports(tmp_path: Path) -> None:
    build_package("Fizyka", [record("sc-1", "Q1")], tmp_path / "a.apkg")
    build_package("Fizyka", [record("sc-1", "changed"), record("sc-2", "Q2")], tmp_path / "b.apkg")
    first = read_package(tmp_path / "a.apkg", tmp_path / "first")
    second = read_package(tmp_path / "b.apkg", tmp_path / "second")
    assert first[1] == second[1] and first[2] == second[2]


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    vault = tmp_path / "vault"
    (vault / "Courses" / "Fizyka" / "Flashcards").mkdir(parents=True)
    CardStore(vault, "Courses").add("Fizyka", "Deck", [NewCard(front="Q", back="A")])
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=vault))
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


def test_export_route_writes_the_package(api: TestClient, auth: dict, tmp_path: Path) -> None:
    target = tmp_path / "deck.apkg"
    reply = api.post("/anki/export", headers=auth, json={"course": "Fizyka", "path": str(target)})
    assert reply.status_code == 200 and reply.json()["notes"] == 1 and target.is_file()


def test_export_does_not_overwrite_unless_asked(
    api: TestClient, auth: dict, tmp_path: Path
) -> None:
    target = tmp_path / "deck.apkg"
    target.write_bytes(b"keep")
    body = {"course": "Fizyka", "path": str(target)}
    refused = api.post("/anki/export", headers=auth, json=body)
    assert refused.status_code == 409 and refused.json()["detail"] == "export_exists"
    assert target.read_bytes() == b"keep"
    allowed = api.post("/anki/export", headers=auth, json={**body, "overwrite": True})
    assert allowed.status_code == 200 and target.read_bytes() != b"keep"


@pytest.mark.parametrize("name", ["deck.txt", "missing/deck.apkg", "relative.apkg", "vault/x.apkg"])
def test_export_route_rejects_bad_paths(
    api: TestClient, auth: dict, tmp_path: Path, name: str
) -> None:
    path = name if name == "relative.apkg" else str(tmp_path / name)
    reply = api.post("/anki/export", headers=auth, json={"course": "Fizyka", "path": path})
    assert reply.status_code == 422


def test_unknown_course_is_404(api: TestClient, auth: dict) -> None:
    assert api.post("/anki/sync", headers=auth, json={"course": "Nope"}).status_code == 404


@respx.mock
def test_sync_route_reports_and_remembers_the_time(
    api: TestClient, auth: dict, tmp_path: Path
) -> None:
    respx.post(ANKI_URL).mock(side_effect=httpx.ConnectError("refused"))
    unreachable = api.post("/anki/sync", headers=auth, json={"course": "Fizyka"})
    assert unreachable.status_code == 503 and unreachable.json()["detail"] == "anki_unreachable"
    assert not (tmp_path / "data" / "anki_sync.json").exists()

    def answer(request: httpx.Request) -> httpx.Response:
        action = json.loads(request.content)["action"]
        result = {"version": 6, "addNotes": [1]}.get(action, [])
        return httpx.Response(200, json={"result": result, "error": None})

    respx.post(ANKI_URL).mock(side_effect=answer)
    done = api.post("/anki/sync", headers=auth, json={"course": "Fizyka"})
    assert done.status_code == 200 and done.json()["added"] == 1 and done.json()["synced_at"]
    assert "Fizyka" in json.loads((tmp_path / "data" / "anki_sync.json").read_text())


@respx.mock
def test_status_is_empty_until_a_sync_then_shows_the_time(api: TestClient, auth: dict) -> None:
    before = api.get("/anki/status", headers=auth, params={"course": "Fizyka"})
    assert before.status_code == 200 and before.json() == {"synced_at": None}
    respx.post(ANKI_URL).mock(
        side_effect=lambda request: httpx.Response(
            200,
            json={
                "result": {"version": 6, "addNotes": [1]}.get(
                    json.loads(request.content)["action"], []
                ),
                "error": None,
            },
        )
    )
    done = api.post("/anki/sync", headers=auth, json={"course": "Fizyka"})
    after = api.get("/anki/status", headers=auth, params={"course": "Fizyka"})
    assert after.json() == {"synced_at": done.json()["synced_at"]}
    assert api.get("/anki/status", headers=auth, params={"course": "Nope"}).status_code == 404

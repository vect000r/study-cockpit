import pytest
import respx
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.integrations.gcal import tokens as t
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from test_deadlines import FakeGoogle


@pytest.fixture
def api(tmp_path, memory_keyring):
    assert memory_keyring is not None
    course = tmp_path / "vault" / "Courses" / "Physics"
    course.mkdir(parents=True)
    (course / "course.md").write_text("---\ntitle: Physics\ncalendar_tag: FIZ\n---\n")
    settings = Settings(data_dir=tmp_path / "data", vault_path=tmp_path / "vault")
    app = create_app(TOKEN, PORT, settings)
    fake = FakeGoogle()
    with respx.mock, TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as client:
        fake.mount()
        yield client, app, fake


def connect(app, scope: str = t.WRITE_SCOPE) -> None:
    app.state.google.set_client("1-a.apps.googleusercontent.com", "s")
    app.state.google.store_grant("r", scope)


def test_requires_connection_and_write_scope(api, auth) -> None:
    client, app, _fake = api
    assert client.get("/deadlines", headers=auth).json()["detail"] == "not_connected"
    connect(app, " ".join(t.READ_SCOPES))
    assert client.get("/deadlines", headers=auth).json()["detail"] == "scope_missing"


def test_create_list_edit_delete(api, auth) -> None:
    client, app, fake = api
    connect(app)
    body = {"course": "Physics", "title": "Lab", "due": "2030-05-01", "all_day": True}
    created = client.post("/deadlines", json=body, headers=auth)
    assert created.status_code == 201
    event_id = created.json()["id"]
    assert fake.events[event_id]["summary"] == "[FIZ] Lab"
    listed = client.get("/deadlines", params={"course": "Physics"}, headers=auth).json()
    assert [row["id"] for row in listed] == [event_id]
    patched = client.patch(f"/deadlines/{event_id}", json={"title": "Report"}, headers=auth)
    assert patched.json()["title"] == "Report"
    assert client.delete(f"/deadlines/{event_id}", headers=auth).status_code == 204
    assert event_id not in fake.events


def test_validation_and_foreign_events(api, auth) -> None:
    client, app, fake = api
    connect(app)
    bad_course = {"course": "Nope", "title": "x", "due": "2030-05-01"}
    assert client.post("/deadlines", json=bad_course, headers=auth).status_code == 422
    empty = {"course": "Physics", "title": " ", "due": "2030-05-01"}
    assert client.post("/deadlines", json=empty, headers=auth).status_code == 422
    bad_due = {"course": "Physics", "title": "x", "due": "tomorrow"}
    assert client.post("/deadlines", json=bad_due, headers=auth).status_code == 422
    client.post(
        "/deadlines", json={"course": "Physics", "title": "x", "due": "2030-05-01"}, headers=auth
    )
    fake.events["foreign"] = {"id": "foreign", "summary": "x", "start": {"date": "2030-01-01"}}
    assert client.patch("/deadlines/foreign", json={"title": "y"}, headers=auth).status_code == 403
    assert client.delete("/deadlines/foreign", headers=auth).status_code == 403
    assert "foreign" in fake.events
    assert client.delete("/deadlines/missing", headers=auth).status_code == 404


def test_config_put_keeps_calendar_id(api, auth) -> None:
    client, app, _fake = api
    connect(app)
    client.get("/deadlines", headers=auth)
    stored = app.state.store.load()
    assert stored.study_calendar_id
    sent = {"courses_dir": "Courses", "embedding_model": stored.embedding_model}
    assert client.put("/config", json=sent, headers=auth).status_code == 200
    assert app.state.store.load().study_calendar_id == stored.study_calendar_id

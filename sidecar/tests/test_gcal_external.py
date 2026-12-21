import logging
import re
from urllib.parse import unquote

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.integrations.gcal import tokens as t
from cockpit.integrations.gcal.external import fold, match_course
from cockpit.settings import Settings
from cockpit.vault.courses import Course
from conftest import PORT, TOKEN
from test_deadlines import FakeGoogle

ALL = " ".join(t.SCOPES)
CALENDARS = [
    {"id": "me@gmail.com", "summary": "Me", "primary": True, "backgroundColor": "#111"},
    {"id": "uni@group", "summary": "Uni", "backgroundColor": "#222"},
    {"id": "fun@group", "summary": "Fun"},
    {"id": "study-cal", "summary": "Study"},
]


class ExternalGoogle(FakeGoogle):
    def __init__(self) -> None:
        super().__init__()
        self.by_calendar: dict[str, list[dict]] = {}
        self.writes: list[str] = []
        self.event_calls = 0

    def mount(self) -> None:
        super().mount()
        respx.get(path__regex=r"/users/me/calendarList$").mock(side_effect=self.calendar_list)
        respx.get(path__regex=r"/calendars/[^/]+/events$").mock(side_effect=self.foreign_events)

    def calendar_list(self, request: httpx.Request) -> httpx.Response:
        token = request.url.params.get("pageToken")
        start = int(token) if token else 0
        body: dict = {"items": CALENDARS[start : start + 2]}
        if start + 2 < len(CALENDARS):
            body["nextPageToken"] = str(start + 2)
        return httpx.Response(200, json=body)

    def foreign_events(self, request: httpx.Request) -> httpx.Response:
        calendar = unquote(request.url.path.split("/")[-2])
        if calendar == "study-cal":
            return self.list_events(request)
        self.event_calls += 1
        return httpx.Response(200, json={"items": self.by_calendar.get(calendar, [])})


def event(identifier: str, title: str, day: str) -> dict:
    return {
        "id": identifier,
        "summary": title,
        "start": {"date": day},
        "htmlLink": "https://g/" + identifier,
    }


@pytest.fixture
def api(tmp_path, memory_keyring):
    assert memory_keyring is not None
    for name, front in (
        ("Physics", "calendar_tag: FIZ\ncode: PHY101\n"),
        ("Łączność", "calendar_tag: Łączność\n"),
    ):
        folder = tmp_path / "vault" / "Courses" / name
        folder.mkdir(parents=True)
        (folder / "course.md").write_text(f"---\ntitle: {name}\n{front}---\n", encoding="utf-8")
    app = create_app(
        TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=tmp_path / "vault")
    )
    fake = ExternalGoogle()
    with respx.mock, TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as client:
        fake.mount()
        app.state.google.set_client("1-a.apps.googleusercontent.com", "s")
        app.state.google.store_grant("r", ALL)
        app.state.store.save(
            app.state.store.load().model_copy(update={"study_calendar_id": "study-cal"})
        )
        fake.calendars.add("study-cal")
        yield client, app, fake


def test_calendars_are_paged_exclude_study_and_default_to_primary(api, auth) -> None:
    client, _app, _fake = api
    rows = client.get("/calendars", headers=auth).json()
    assert [row["id"] for row in rows] == ["me@gmail.com", "uni@group", "fun@group"]
    assert [row["selected"] for row in rows] == [True, False, False]
    assert rows[1]["color"] == "#222" and rows[0]["primary"] is True


def test_selection_is_validated_and_saved(api, auth) -> None:
    client, app, _fake = api
    bad = client.put("/calendars/selection", json={"ids": ["nope"]}, headers=auth)
    assert bad.status_code == 422
    study = client.put("/calendars/selection", json={"ids": ["study-cal"]}, headers=auth)
    assert study.status_code == 422
    ok = client.put("/calendars/selection", json={"ids": ["uni@group"]}, headers=auth)
    assert [row["selected"] for row in ok.json()] == [False, True, False]
    assert app.state.store.load().read_calendars == ["uni@group"]


def test_scope_missing_without_read_scopes(api, auth) -> None:
    client, app, _fake = api
    app.state.google.store_grant(None, t.WRITE_SCOPE)
    assert client.get("/calendars", headers=auth).json()["detail"] == "scope_missing"
    assert client.put("/calendars/selection", json={"ids": []}, headers=auth).status_code == 409


def test_external_rows_merge_in_order_and_match_courses(api, auth) -> None:
    client, _app, fake = api
    client.put("/calendars/selection", json={"ids": ["me@gmail.com", "uni@group"]}, headers=auth)
    fake.by_calendar["me@gmail.com"] = [event("a", "[FIZ] Lab report", "2030-05-03")]
    fake.by_calendar["uni@group"] = [
        event("b", "PHY101 midterm", "2030-05-01"),
        event("c", "ŁĄCZNOŚĆ kolokwium", "2030-05-02"),
        event("d", "Dentist", "2030-05-04"),
    ]
    client.post(
        "/deadlines",
        json={"course": "Physics", "title": "Own", "due": "2030-05-05", "all_day": True},
        headers=auth,
    )
    rows = client.get("/deadlines", headers=auth).json()
    assert [row["title"] for row in rows] == [
        "PHY101 midterm",
        "ŁĄCZNOŚĆ kolokwium",
        "[FIZ] Lab report",
        "Dentist",
        "Own",
    ]
    assert [row["course"] for row in rows] == ["Physics", "Łączność", "Physics", None, "Physics"]
    assert [row["source"] for row in rows] == ["external"] * 4 + ["study"]
    assert rows[0]["calendar"] == "Uni" and rows[0]["read_only"] is True


def test_external_events_are_cached(api, auth) -> None:
    client, _app, fake = api
    fake.by_calendar["me@gmail.com"] = [event("a", "Thing", "2030-05-03")]
    client.get("/deadlines", headers=auth)
    client.get("/deadlines", headers=auth)
    assert fake.event_calls == 1


def test_external_ids_are_read_only_and_nothing_is_written(api, auth) -> None:
    client, _app, fake = api
    fake.by_calendar["me@gmail.com"] = [event("a", "Thing", "2030-05-03")]
    row = client.get("/deadlines", headers=auth).json()[0]
    assert (
        client.patch(f"/deadlines/{row['id']}", json={"title": "x"}, headers=auth).status_code
        == 403
    )
    assert client.delete(f"/deadlines/{row['id']}", headers=auth).status_code == 403
    assert fake.events == {} and fake.by_calendar["me@gmail.com"][0]["summary"] == "Thing"


def test_logs_hold_counts_but_no_titles(api, auth, caplog: pytest.LogCaptureFixture) -> None:
    client, _app, fake = api
    caplog.set_level(logging.DEBUG)
    fake.by_calendar["me@gmail.com"] = [event("a", "Secret appointment", "2030-05-03")]
    client.get("/deadlines", headers=auth)
    assert "Secret appointment" not in caplog.text
    assert "external events: 1 from 1 calendars" in caplog.text


def test_matching_rules() -> None:
    courses = [Course(name="Physics", title="P", calendar_tag="FIZ", code="PHY101")]
    assert match_course("[fiz] quiz", courses) == "Physics"
    assert match_course("Quiz phy101 today", courses) == "Physics"
    assert match_course("Prefizyka", courses) is None
    assert fold("Łódź Żółć") == "lodz zolc"
    assert re.fullmatch(r"\w+", fold("Ą"))

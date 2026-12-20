import asyncio
import json
import re

import httpx
import pytest
import respx

from cockpit.config.store import ConfigStore
from cockpit.integrations.gcal import tokens as t
from cockpit.integrations.gcal.calendar import BASE, CalendarApi
from cockpit.integrations.gcal.deadlines import Deadline, DeadlineService
from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens
from cockpit.vault.courses import Course

PHYSICS = Course(name="Physics", title="Physics 101", calendar_tag="FIZ")
MATH = Course(name="Math", title="Math")
COURSES = [PHYSICS, MATH]


class FakeGoogle:
    def __init__(self) -> None:
        self.calendars: set[str] = set()
        self.events: dict[str, dict] = {}
        self.inserted_calendars = 0
        self.list_calls = 0

    def mount(self) -> None:
        respx.route(host="127.0.0.1").pass_through()
        respx.post(t.TOKEN_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "a", "expires_in": 3600})
        )
        respx.post(f"{BASE}/calendars").mock(side_effect=self.insert_calendar)
        respx.get(re.compile(rf"{BASE}/calendars/[^/]+$")).mock(side_effect=self.get_calendar)
        respx.get(path__regex=r"/calendars/[^/]+/events$").mock(side_effect=self.list_events)
        respx.post(re.compile(rf"{BASE}/calendars/[^/]+/events$")).mock(side_effect=self.add)
        event = re.compile(rf"{BASE}/calendars/[^/]+/events/[^/]+$")
        respx.get(event).mock(side_effect=self.get_event)
        respx.patch(event).mock(side_effect=self.patch_event)
        respx.delete(event).mock(side_effect=self.delete_event)

    def insert_calendar(self, _request: httpx.Request) -> httpx.Response:
        self.inserted_calendars += 1
        identifier = f"cal{self.inserted_calendars}"
        self.calendars.add(identifier)
        return httpx.Response(200, json={"id": identifier})

    def get_calendar(self, request: httpx.Request) -> httpx.Response:
        found = request.url.path.rsplit("/", 1)[1] in self.calendars
        return httpx.Response(200 if found else 404, json={})

    def list_events(self, request: httpx.Request) -> httpx.Response:
        self.list_calls += 1
        token = request.url.params.get("pageToken")
        ids = sorted(self.events)
        start = int(token) if token else 0
        page = ids[start : start + 2]
        body: dict = {"items": [self.events[i] for i in page]}
        if start + 2 < len(ids):
            body["nextPageToken"] = str(start + 2)
        return httpx.Response(200, json=body)

    def add(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        body["htmlLink"] = f"https://calendar.google.com/{body['id']}"
        self.events[body["id"]] = body
        return httpx.Response(200, json=body)

    def get_event(self, request: httpx.Request) -> httpx.Response:
        event = self.events.get(request.url.path.rsplit("/", 1)[1])
        return httpx.Response(200 if event else 404, json=event or {})

    def patch_event(self, request: httpx.Request) -> httpx.Response:
        event = self.events[request.url.path.rsplit("/", 1)[1]]
        event.update(json.loads(request.content))
        return httpx.Response(200, json=event)

    def delete_event(self, request: httpx.Request) -> httpx.Response:
        self.events.pop(request.url.path.rsplit("/", 1)[1], None)
        return httpx.Response(204)


@pytest.fixture
def setup(tmp_path, memory_keyring):
    assert memory_keyring is not None
    tokens = GoogleTokens()
    tokens.set_client("1-a.apps.googleusercontent.com", "s")
    tokens.store_grant("r", t.WRITE_SCOPE)
    store = ConfigStore(tmp_path)
    fake = FakeGoogle()
    with respx.mock:
        fake.mount()
        yield DeadlineService(CalendarApi(tokens), store), fake, store


def run(coro):
    return asyncio.run(coro)


def test_calendar_creation_is_idempotent(setup) -> None:
    service, fake, store = setup
    first = run(service.calendar_id("Europe/Warsaw"))
    second = run(service.calendar_id())
    assert first == second == store.load().study_calendar_id
    assert fake.inserted_calendars == 1


def test_missing_calendar_is_recreated(setup) -> None:
    service, fake, store = setup
    first = run(service.calendar_id())
    fake.calendars.clear()
    second = run(service.calendar_id())
    assert second != first and store.load().study_calendar_id == second
    assert fake.inserted_calendars == 2


def test_create_timed_and_all_day_events(setup) -> None:
    service, fake, _store = setup
    timed = run(
        service.create(PHYSICS, "Lab report", "2030-05-01T10:00:00+02:00", False, "https://r")
    )
    day = run(service.create(MATH, "Exam", "2030-05-03", True))
    event = fake.events[timed.id]
    assert event["summary"] == "[FIZ] Lab report"
    assert "dateTime" in event["start"] and "https://r" in event["description"]
    assert event["extendedProperties"]["private"] == {
        "cockpit_course": "Physics",
        "cockpit_repo": "https://r",
        "cockpit_id": timed.id,
    }
    assert fake.events[day.id]["summary"] == "[Math] Exam"
    assert fake.events[day.id]["end"] == {"date": "2030-05-04"}
    assert day.all_day and not timed.all_day


def test_listing_maps_by_extended_properties_and_pages(setup) -> None:
    service, fake, _store = setup
    for number in range(5):
        run(
            service.create(
                PHYSICS if number % 2 else MATH, f"Task {number}", f"2030-05-0{number + 1}", True
            )
        )
    fake.events["foreign"] = {
        "id": "foreign",
        "summary": "[FIZ] Hand made",
        "start": {"date": "2030-01-01"},
    }
    rows = run(service.upcoming(COURSES, None))
    assert [row.title for row in rows] == [f"Task {n}" for n in range(5)]
    assert fake.list_calls == 3
    assert {row.course for row in rows} == {"Physics", "Math"}
    assert [row.title for row in run(service.upcoming(COURSES, "Physics"))] == ["Task 1", "Task 3"]


def test_update_and_delete_only_owned_events(setup) -> None:
    service, fake, _store = setup
    row = run(service.create(PHYSICS, "Old", "2030-05-01", True))
    updated = run(
        service.update(row.id, COURSES, "New", "Math", "2030-06-01T08:00:00+00:00", False, None)
    )
    assert fake.events[row.id]["summary"] == "[Math] New"
    assert updated.title == "New" and not updated.all_day
    fake.events["foreign"] = {"id": "foreign", "summary": "x", "start": {"date": "2030-01-01"}}
    for action in (
        lambda: service.update("foreign", COURSES, "t", None, None, None, None),
        lambda: service.delete("foreign"),
    ):
        with pytest.raises(GoogleError) as caught:
            run(action())
        assert caught.value.code == "not_editable"
    run(service.delete(row.id))
    assert row.id not in fake.events


def test_extra_source_is_merged_in_order(setup) -> None:
    service, _fake, _store = setup
    run(service.create(MATH, "Later", "2030-07-01", True))

    async def extra(_window, _courses):
        return [run_deadline("2030-01-01")]

    def run_deadline(start: str):
        return Deadline(
            id="x", title="Extra", course=None, start=start, all_day=True, link=None, repo_link=None
        )

    service.sources.append(extra)
    assert [row.title for row in run(service.upcoming(COURSES, None))] == ["Extra", "Later"]


def test_timed_and_all_day_sort_by_real_time(setup) -> None:
    service, _fake, _store = setup
    run(service.create(MATH, "Day", "2030-05-01", True))
    run(service.create(MATH, "Night", "2030-04-30T23:00:00-12:00", False))
    assert [row.title for row in run(service.upcoming(COURSES, None))] == ["Day", "Night"]

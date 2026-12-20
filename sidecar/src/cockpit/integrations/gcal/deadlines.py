import asyncio
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel

from cockpit.config.store import ConfigStore
from cockpit.integrations.gcal.calendar import CalendarApi
from cockpit.integrations.gcal.tokens import GoogleError
from cockpit.vault.courses import Course

CALENDAR_NAME = "Study"
DEFAULT_WINDOW_DAYS = 60
TAG_PREFIX = re.compile(r"^\[[^\]]*\]\s*")


class Deadline(BaseModel):
    id: str
    title: str
    course: str | None
    start: str
    all_day: bool
    link: str | None
    repo_link: str | None


class Window(BaseModel):
    start: datetime
    end: datetime


Source = Callable[[Window, list[Course]], Awaitable[list[Deadline]]]


def tag_of(course: Course) -> str:
    return course.calendar_tag or course.name


def moment(due: str) -> datetime:
    parsed = datetime.fromisoformat(due)
    return parsed if parsed.tzinfo else parsed.astimezone()


def time_fields(due: str, all_day: bool) -> dict:
    if all_day:
        day = date.fromisoformat(due[:10])
        return {
            "start": {"date": day.isoformat()},
            "end": {"date": (day + timedelta(1)).isoformat()},
        }
    start = moment(due)
    return {
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": (start + timedelta(hours=1)).isoformat()},
    }


def details(course: Course, repo_link: str | None) -> dict:
    description = f"Course: {course.title}" + (f"\n{repo_link}" if repo_link else "")
    private = {"cockpit_course": course.name}
    if repo_link:
        private["cockpit_repo"] = repo_link
    return {"description": description, "extendedProperties": {"private": private}}


def starts_at(row: Deadline) -> datetime:
    return moment(row.start)


def to_deadline(event: dict) -> Deadline | None:
    private = event.get("extendedProperties", {}).get("private", {})
    if "cockpit_id" not in private:
        return None
    start = event.get("start", {})
    return Deadline(
        id=event["id"],
        title=TAG_PREFIX.sub("", event.get("summary", "")),
        course=private.get("cockpit_course"),
        start=start.get("dateTime") or start.get("date", ""),
        all_day="date" in start,
        link=event.get("htmlLink"),
        repo_link=private.get("cockpit_repo"),
    )


class DeadlineService:
    def __init__(self, api: CalendarApi, store: ConfigStore) -> None:
        self.api = api
        self.store = store
        self.lock = asyncio.Lock()
        self.sources: list[Source] = [self.study_events]

    async def calendar_id(self, timezone: str | None = None) -> str:
        async with self.lock:
            config = self.store.load()
            if config.study_calendar_id:
                try:
                    await self.api.get_calendar(config.study_calendar_id)
                    return config.study_calendar_id
                except GoogleError as error:
                    if error.code != "not_found":
                        raise
            created = await self.api.insert_calendar(CALENDAR_NAME, timezone)
            self.store.save(config.model_copy(update={"study_calendar_id": created["id"]}))
            return created["id"]

    async def study_events(self, window: Window, _courses: list[Course]) -> list[Deadline]:
        params = {
            "timeMin": window.start.isoformat(),
            "timeMax": window.end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
        }
        events = await self.api.list_events(await self.calendar_id(), params)
        return [row for row in map(to_deadline, events) if row is not None]

    async def upcoming(
        self, courses: list[Course], course: str | None, days: int = DEFAULT_WINDOW_DAYS
    ) -> list[Deadline]:
        now = datetime.now(UTC)
        window = Window(start=now, end=now + timedelta(days=days))
        rows = [row for source in self.sources for row in await source(window, courses)]
        if course:
            rows = [row for row in rows if row.course == course]
        return sorted(rows, key=starts_at)

    async def create(
        self,
        course: Course,
        title: str,
        due: str,
        all_day: bool,
        repo_link: str | None = None,
        timezone: str | None = None,
    ) -> Deadline:
        calendar_id = await self.calendar_id(timezone)
        event_id = uuid.uuid4().hex
        body = {
            "id": event_id,
            "summary": f"[{tag_of(course)}] {title}",
            **time_fields(due, all_day),
            **details(course, repo_link),
        }
        body["extendedProperties"]["private"]["cockpit_id"] = event_id
        created = await self.api.insert_event(calendar_id, body)
        return to_deadline(created) or Deadline(
            id=event_id,
            title=title,
            course=course.name,
            start=due,
            all_day=all_day,
            link=None,
            repo_link=repo_link,
        )

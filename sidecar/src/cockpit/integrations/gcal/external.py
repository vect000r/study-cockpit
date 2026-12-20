import logging
import re
import time
import unicodedata
from collections.abc import Callable

from cockpit.config.store import ConfigStore
from cockpit.integrations.gcal.calendar import CalendarApi
from cockpit.integrations.gcal.deadlines import Deadline, Window
from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens
from cockpit.vault.courses import Course

CACHE_SECONDS = 300.0
PREFIX = re.compile(r"^\s*\[([^\]]*)\]")
log = logging.getLogger(__name__)


def fold(text: str) -> str:
    plain = text.casefold().replace("ł", "l")
    decomposed = unicodedata.normalize("NFKD", plain)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def match_course(title: str, courses: list[Course]) -> str | None:
    folded = fold(title)
    prefix = PREFIX.match(folded)
    for course in courses:
        names = {fold(value) for value in (course.calendar_tag, course.code, course.name) if value}
        if prefix and prefix.group(1).strip() in names:
            return course.name
    for course in courses:
        words = {fold(value) for value in (course.calendar_tag, course.code) if value}
        if any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", folded) for word in words):
            return course.name
    return None


class ExternalCalendars:
    def __init__(
        self,
        api: CalendarApi,
        store: ConfigStore,
        tokens: GoogleTokens,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.api = api
        self.store = store
        self.tokens = tokens
        self.clock = clock
        self.cache: dict[tuple[str, str, str], tuple[float, list[dict]]] = {}

    def require_read(self) -> None:
        if not self.tokens.connected():
            raise GoogleError("not_connected")
        if not self.tokens.can_read():
            raise GoogleError("scope_missing")

    async def entries(self) -> list[dict]:
        self.require_read()
        config = self.store.load()
        rows = [
            item
            for item in await self.api.list_calendars()
            if item["id"] != config.study_calendar_id
        ]
        chosen = config.read_calendars
        return [
            {
                "id": item["id"],
                "summary": item.get("summaryOverride") or item.get("summary", ""),
                "color": item.get("backgroundColor"),
                "primary": bool(item.get("primary")),
                "selected": item["id"] in chosen
                if chosen is not None
                else bool(item.get("primary")),
            }
            for item in rows
        ]

    async def select(self, ids: list[str]) -> list[dict]:
        known = {entry["id"] for entry in await self.entries()}
        if not set(ids) <= known:
            raise ValueError("unknown_calendar")
        self.store.save(self.store.load().model_copy(update={"read_calendars": sorted(set(ids))}))
        self.cache.clear()
        return await self.entries()

    async def events_of(self, calendar_id: str, window: Window) -> list[dict]:
        key = (calendar_id, window.start.date().isoformat(), window.end.date().isoformat())
        cached = self.cache.get(key)
        if cached and self.clock() - cached[0] < CACHE_SECONDS:
            return cached[1]
        params = {
            "timeMin": window.start.isoformat(),
            "timeMax": window.end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
        }
        events = await self.api.list_events(calendar_id, params)
        self.cache[key] = (self.clock(), events)
        return events

    async def source(self, window: Window, courses: list[Course]) -> list[Deadline]:
        try:
            chosen = [entry for entry in await self.entries() if entry["selected"]]
            rows: list[Deadline] = []
            for entry in chosen:
                for event in await self.events_of(entry["id"], window):
                    start = event.get("start", {})
                    if event.get("status") == "cancelled" or not start:
                        continue
                    title = event.get("summary", "")
                    rows.append(
                        Deadline(
                            id=f"ext:{event['id']}",
                            title=title,
                            course=match_course(title, courses),
                            start=start.get("dateTime") or start.get("date", ""),
                            all_day="date" in start,
                            link=event.get("htmlLink"),
                            repo_link=None,
                            source="external",
                            calendar=entry["summary"],
                            read_only=True,
                        )
                    )
        except GoogleError as error:
            log.warning("external calendars skipped: %s", error.code)
            return []
        log.info("external events: %d from %d calendars", len(rows), len(chosen))
        return rows

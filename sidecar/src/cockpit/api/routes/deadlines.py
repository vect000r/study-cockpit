from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit import secrets
from cockpit.api.routes.courses import vault_of
from cockpit.integrations.gcal.deadlines import (
    DEFAULT_WINDOW_DAYS,
    Deadline,
    DeadlineService,
    time_fields,
)
from cockpit.integrations.gcal.tokens import GoogleError
from cockpit.vault.courses import Course, list_courses

router = APIRouter()
STATUS = {
    "not_connected": 409,
    "reauthorize": 409,
    "scope_missing": 409,
    "not_found": 404,
    "not_editable": 403,
    "conflict": 409,
}


class NewDeadline(BaseModel):
    course: str
    title: str
    due: str
    all_day: bool = False
    repo_link: str | None = None
    timezone: str | None = None


class DeadlinePatch(BaseModel):
    course: str | None = None
    title: str | None = None
    due: str | None = None
    all_day: bool | None = None
    repo_link: str | None = None


def refuse_external(event_id: str) -> None:
    if event_id.startswith("ext:"):
        raise HTTPException(status_code=403, detail="read_only")


def service_of(request: Request) -> DeadlineService:
    tokens = request.app.state.google
    try:
        if not tokens.connected():
            raise HTTPException(status_code=409, detail="not_connected")
        if not tokens.can_write():
            raise HTTPException(status_code=409, detail="scope_missing")
    except secrets.SecretsUnavailable:
        raise HTTPException(status_code=503, detail="keychain_unavailable") from None
    return request.app.state.deadlines


def courses_of(request: Request) -> list[Course]:
    vault, courses_dir = vault_of(request)
    return list_courses(vault, courses_dir)


def failure(error: GoogleError) -> HTTPException:
    return HTTPException(status_code=STATUS.get(error.code, 502), detail=error.code)


def known_course(courses: list[Course], name: str) -> Course:
    for course in courses:
        if course.name == name:
            return course
    raise HTTPException(status_code=422, detail="unknown_course")


def valid_due(due: str) -> None:
    try:
        time_fields(due, len(due) <= 10)
    except ValueError:
        raise HTTPException(status_code=422, detail="invalid_due") from None


@router.get("/deadlines")
async def read_deadlines(
    request: Request, course: str | None = None, days: int = DEFAULT_WINDOW_DAYS
) -> list[Deadline]:
    service = service_of(request)
    try:
        return await service.upcoming(courses_of(request), course, max(1, min(days, 365)))
    except GoogleError as error:
        raise failure(error) from None


@router.post("/deadlines", status_code=201)
async def add_deadline(body: NewDeadline, request: Request) -> Deadline:
    service = service_of(request)
    course = known_course(courses_of(request), body.course)
    if not body.title.strip():
        raise HTTPException(status_code=422, detail="invalid_title")
    valid_due(body.due)
    try:
        return await service.create(
            course, body.title, body.due, body.all_day, body.repo_link, body.timezone
        )
    except GoogleError as error:
        raise failure(error) from None


@router.patch("/deadlines/{event_id}")
async def edit_deadline(event_id: str, body: DeadlinePatch, request: Request) -> Deadline:
    refuse_external(event_id)
    service = service_of(request)
    courses = courses_of(request)
    if body.course is not None:
        known_course(courses, body.course)
    if body.due is not None:
        valid_due(body.due)
    try:
        return await service.update(
            event_id, courses, body.title, body.course, body.due, body.all_day, body.repo_link
        )
    except LookupError:
        raise HTTPException(status_code=422, detail="unknown_course") from None
    except GoogleError as error:
        raise failure(error) from None


@router.delete("/deadlines/{event_id}", status_code=204)
async def remove_deadline(event_id: str, request: Request) -> None:
    refuse_external(event_id)
    service = service_of(request)
    try:
        await service.delete(event_id)
    except GoogleError as error:
        raise failure(error) from None

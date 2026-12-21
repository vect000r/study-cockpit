from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from cockpit import secrets
from cockpit.api.routes.courses import vault_of
from cockpit.integrations.gcal.deadlines import moment
from cockpit.integrations.gcal.tokens import GoogleError
from cockpit.integrations.github.gh import GhError, TtlCache, valid_repo
from cockpit.integrations.github.repos import (
    MineEntry,
    RepoEntry,
    linked_status,
    list_mine,
    with_deadlines,
)
from cockpit.vault.course_repos import write_repos
from cockpit.vault.courses import Course, list_courses
from cockpit.vault.paths import safe_join

router = APIRouter()


class LinkRequest(BaseModel):
    course: str
    repo: str


def find_course(request: Request, name: str) -> tuple[Course, Path]:
    vault, courses_dir = vault_of(request)
    for course in list_courses(vault, courses_dir):
        if course.name == name:
            return course, safe_join(safe_join(vault, courses_dir), course.name)
    raise HTTPException(status_code=404, detail="Unknown course")


def cache_of(request: Request) -> TtlCache:
    if not hasattr(request.app.state, "gh_cache"):
        request.app.state.gh_cache = TtlCache()
    return request.app.state.gh_cache


def edit_links(request: Request, course_name: str, repo: str, add: bool) -> Course:
    if not valid_repo(repo):
        raise HTTPException(status_code=422, detail="Invalid repository name")
    course, folder = find_course(request, course_name)
    kept = [name for name in course.repos if name != repo]
    write_repos(folder / "course.md", [*kept, repo] if add else kept)
    return find_course(request, course_name)[0]


async def course_deadlines(request: Request, course: Course) -> list[tuple[str, date]]:
    try:
        if not request.app.state.google.connected():
            return []
        rows = await request.app.state.deadlines.upcoming([course], course.name)
    except (GoogleError, secrets.SecretsUnavailable):
        return []
    return [(row.title, moment(row.start).astimezone().date()) for row in rows if row.start]


@router.get("/repos")
async def repos(course: str, request: Request, refresh: bool = False) -> list[RepoEntry]:
    found = find_course(request, course)[0]
    cache = cache_of(request)
    if refresh:
        cache.clear()
    entries = await run_in_threadpool(linked_status, found.repos, cache)
    rows = await course_deadlines(request, found) if found.repos else []
    return with_deadlines(entries, rows, datetime.now().astimezone().date())


@router.get("/repos/mine")
def repos_mine(course: str, request: Request, refresh: bool = False) -> list[MineEntry]:
    found = find_course(request, course)[0]
    cache = cache_of(request)
    if refresh:
        cache.clear()
    try:
        return list_mine(found, cache)
    except GhError as error:
        status = 503 if error.code in {"gh_missing", "gh_auth"} else 502
        raise HTTPException(status_code=status, detail=error.code) from error


@router.post("/repos/link")
def link(body: LinkRequest, request: Request) -> Course:
    return edit_links(request, body.course, body.repo, add=True)


@router.delete("/repos/link")
def unlink(course: str, repo: str, request: Request) -> Course:
    return edit_links(request, course, repo, add=False)

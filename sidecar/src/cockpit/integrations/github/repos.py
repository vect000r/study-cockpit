import re
import unicodedata
from collections.abc import Callable
from datetime import date
from typing import Any

from pydantic import BaseModel

from cockpit.integrations.github.gh import GhError, TtlCache, run_gh, valid_repo
from cockpit.vault.courses import Course
from cockpit.vault.paths import POLISH

Runner = Callable[[list[str]], Any]
MINE_FIELDS = "nameWithOwner,description,isPrivate,isArchived,updatedAt,url"
MIN_TOKEN = 3
CI_CONCLUSIONS = {"success": "success", "failure": "failure", "timed_out": "failure"}


class LastCommit(BaseModel):
    sha: str
    message: str
    date: str | None = None


class RepoDeadline(BaseModel):
    title: str
    days_left: int


class RepoEntry(BaseModel):
    repo: str
    url: str
    default_branch: str | None = None
    last_commit: LastCommit | None = None
    open_issues: int = 0
    open_prs: int = 0
    ci: str = "none"
    deadline: RepoDeadline | None = None
    error: str | None = None


class MineEntry(BaseModel):
    repo: str
    description: str | None = None
    is_private: bool
    is_archived: bool
    updated_at: str
    url: str
    suggested: bool


def repo_url(name: str) -> str:
    return f"https://github.com/{name}"


def read_last_commit(commits: list[dict[str, Any]]) -> LastCommit | None:
    if not commits:
        return None
    commit = commits[0]
    detail = commit.get("commit", {})
    message = str(detail.get("message", "")).splitlines()
    return LastCommit(
        sha=str(commit.get("sha", ""))[:7],
        message=message[0] if message else "",
        date=detail.get("committer", {}).get("date"),
    )


def read_ci(payload: dict[str, Any]) -> str:
    runs = payload.get("workflow_runs", [])
    if not runs:
        return "none"
    return CI_CONCLUSIONS.get(str(runs[0].get("conclusion")), "none")


def fetch_status(name: str, runner: Runner = run_gh) -> RepoEntry:
    if not valid_repo(name):
        raise ValueError("Invalid repository name")
    base = f"repos/{name}"
    info = runner(["api", base])
    commits = runner(["api", f"{base}/commits?per_page=1"])
    issues = runner(["api", f"{base}/issues?state=open&per_page=50"])
    pulls = runner(["api", f"{base}/pulls?state=open"])
    runs = runner(["api", f"{base}/actions/runs?per_page=1"])
    return RepoEntry(
        repo=name,
        url=str(info.get("html_url") or repo_url(name)),
        default_branch=info.get("default_branch"),
        last_commit=read_last_commit(commits),
        open_issues=sum(1 for issue in issues if "pull_request" not in issue),
        open_prs=len(pulls),
        ci=read_ci(runs),
    )


def linked_status(names: list[str], cache: TtlCache, runner: Runner = run_gh) -> list[RepoEntry]:
    entries = []
    for name in names:
        try:
            entries.append(
                cache.get_or_load(f"status:{name}", lambda n=name: fetch_status(n, runner))
            )
        except GhError as error:
            entries.append(RepoEntry(repo=name, url=repo_url(name), error=error.code))
        except ValueError:
            entries.append(RepoEntry(repo=name, url=repo_url(name), error="invalid_repo"))
    return entries


def nearest_deadline(name: str, rows: list[tuple[str, date]], today: date) -> RepoDeadline | None:
    short = name.rsplit("/", 1)[-1].lower()
    due = [(day, title) for title, day in rows if day >= today and short in title.lower()]
    if not due:
        return None
    day, title = min(due, key=lambda row: row[0])
    return RepoDeadline(title=title, days_left=(day - today).days)


def with_deadlines(
    entries: list[RepoEntry], rows: list[tuple[str, date]], today: date
) -> list[RepoEntry]:
    return [
        entry.model_copy(update={"deadline": nearest_deadline(entry.repo, rows, today)})
        for entry in entries
    ]


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.translate(POLISH))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def tokens(text: str) -> set[str]:
    return {part for part in re.split(r"[^a-z0-9]+", fold(text)) if len(part) >= MIN_TOKEN}


def course_tokens(course: Course) -> set[str]:
    found = tokens(course.name)
    for extra in (course.code, course.calendar_tag):
        found |= tokens(extra or "")
    return found


def list_mine(course: Course, cache: TtlCache, runner: Runner = run_gh) -> list[MineEntry]:
    raw = cache.get_or_load(
        "mine", lambda: runner(["repo", "list", "--json", MINE_FIELDS, "--limit", "200"])
    )
    wanted = course_tokens(course)
    entries = [
        MineEntry(
            repo=item["nameWithOwner"],
            description=item.get("description") or None,
            is_private=bool(item.get("isPrivate")),
            is_archived=bool(item.get("isArchived")),
            updated_at=str(item.get("updatedAt", "")),
            url=str(item.get("url") or repo_url(item["nameWithOwner"])),
            suggested=bool(tokens(item["nameWithOwner"].split("/", 1)[-1]) & wanted),
        )
        for item in raw
    ]
    entries.sort(key=lambda entry: entry.updated_at, reverse=True)
    entries.sort(key=lambda entry: (entry.is_archived, not entry.suggested))
    return entries

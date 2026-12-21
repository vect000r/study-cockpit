from datetime import date
from pathlib import Path

import pytest

from cockpit.integrations.github.gh import GhError, TtlCache, run_gh, valid_repo
from cockpit.integrations.github.repos import (
    RepoDeadline,
    fetch_status,
    list_mine,
    nearest_deadline,
)
from cockpit.vault.courses import Course
from gh_fakes import install_fake_gh, recorded


@pytest.mark.parametrize("name", ["me/repo", "a-b/c.d_e", "x/y-1"])
def test_valid_repo_names(name: str) -> None:
    assert valid_repo(name)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "repo",
        "me/",
        "/repo",
        "me/re po",
        "me/../x",
        "me/..",
        "-me/x",
        "a/b/c",
        "me/x;ls",
        "me/x\n",
    ],
)
def test_invalid_repo_names(name: str) -> None:
    assert not valid_repo(name)


def test_invalid_name_never_starts_a_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = install_fake_gh(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        fetch_status("me/x;rm -rf")
    assert recorded(log) == []


def test_status_uses_the_documented_calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    log = install_fake_gh(tmp_path, monkeypatch)
    entry = fetch_status("me/fizyka-projekt")
    assert [call[1] for call in recorded(log)] == [
        "repos/me/fizyka-projekt",
        "repos/me/fizyka-projekt/commits?per_page=1",
        "repos/me/fizyka-projekt/issues?state=open&per_page=50",
        "repos/me/fizyka-projekt/pulls?state=open",
        "repos/me/fizyka-projekt/actions/runs?per_page=1",
    ]
    assert entry.default_branch == "main" and entry.ci == "success"
    assert entry.last_commit.sha == "abcdef0" and entry.last_commit.message == "Fix the plot"
    assert entry.last_commit.date == "2026-04-02T10:00:00Z"
    assert (entry.open_issues, entry.open_prs) == (2, 1)


def test_mine_puts_suggestions_first_and_archived_last(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch)
    course = Course(name="Fizyka", title="Fizyka", code="PHY101")
    names = [entry.repo for entry in list_mine(course, TtlCache())]
    assert names == ["me/fizyka-projekt", "me/alpha", "me/zeta-notes", "me/fizyka-lab"]


def test_mine_matches_code_and_ignores_diacritics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch)
    course = Course(name="Łączność", title="x", calendar_tag="Zeta")
    entries = list_mine(course, TtlCache())
    assert entries[0].repo == "me/zeta-notes" and entries[0].suggested
    assert not any(entry.suggested for entry in entries[1:])


def test_missing_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(GhError) as raised:
        run_gh(["api", "x"])
    assert raised.value.code == "gh_missing"


def test_signed_out_and_garbage_and_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch, "auth")
    with pytest.raises(GhError) as auth:
        run_gh(["api", "x"])
    assert auth.value.code == "gh_auth"
    monkeypatch.setenv("FAKE_GH_MODE", "garbage")
    with pytest.raises(GhError) as garbage:
        run_gh(["api", "x"])
    assert garbage.value.code == "gh_failed"
    monkeypatch.setenv("FAKE_GH_MODE", "slow")
    with pytest.raises(GhError) as slow:
        run_gh(["api", "x"], timeout=0.5)
    assert slow.value.code == "gh_timeout"


def test_cache_expires_with_a_fake_clock() -> None:
    now = [0.0]
    cache = TtlCache(ttl=300, clock=lambda: now[0])
    calls: list[int] = []

    def load() -> int:
        calls.append(1)
        return len(calls)

    assert cache.get_or_load("k", load) == 1
    now[0] = 299
    assert cache.get_or_load("k", load) == 1
    now[0] = 301
    assert cache.get_or_load("k", load) == 2


def test_nearest_deadline_ignores_past_and_unrelated_rows() -> None:
    today = date(2030, 5, 10)
    rows = [
        ("Old proj-x", date(2030, 5, 9)),
        ("Other", date(2030, 5, 11)),
        ("Later proj-x", date(2030, 5, 20)),
        ("Today PROJ-X", today),
    ]
    assert nearest_deadline("me/proj-x", rows, today) == RepoDeadline(
        title="Today PROJ-X", days_left=0
    )
    assert nearest_deadline("me/missing", rows, today) is None

import json
import os
import stat
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.integrations.github.gh import GhError, TtlCache, run_gh, valid_repo
from cockpit.integrations.github.repos import fetch_status, list_mine
from cockpit.settings import Settings
from cockpit.vault.course_repos import write_repos
from cockpit.vault.courses import Course
from conftest import PORT, TOKEN

WINDOWS = sys.platform == "win32"
FAKE = Path(__file__).parent / "fixtures" / "fake_gh.py"


def install_fake_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str = "ok") -> Path:
    directory = tmp_path / "bin"
    directory.mkdir(exist_ok=True)
    if WINDOWS:
        (directory / "gh.cmd").write_text(f'@"{sys.executable}" "{FAKE}" %*\r\n')
    else:
        script = directory / "gh"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "gh.log"
    system = os.environ.get("SYSTEMROOT", "") + r"\System32"
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{system}" if WINDOWS else str(directory))
    monkeypatch.setenv("FAKE_GH_MODE", mode)
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    return log


def recorded(log: Path) -> list[list[str]]:
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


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


def test_front_matter_edit_keeps_other_keys(tmp_path: Path) -> None:
    manifest = tmp_path / "course.md"
    manifest.write_text(
        "---\ntitle: Fizyka\ncode: PHY\nrepos:\n  - old/one\ncalendar_tag: f\n---\n# Body\n"
    )
    write_repos(manifest, ["old/one", "me/two"])
    assert manifest.read_text() == (
        "---\ntitle: Fizyka\ncode: PHY\nrepos:\n  - old/one\n  - me/two\n"
        "calendar_tag: f\n---\n# Body\n"
    )
    write_repos(manifest, [])
    assert manifest.read_text() == "---\ntitle: Fizyka\ncode: PHY\ncalendar_tag: f\n---\n# Body\n"


def test_front_matter_is_created_when_missing(tmp_path: Path) -> None:
    manifest = tmp_path / "course.md"
    manifest.write_text("# Notes\n")
    write_repos(manifest, ["me/one"])
    assert manifest.read_text() == "---\nrepos:\n  - me/one\n---\n# Notes\n"


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    vault = tmp_path / "vault"
    course = vault / "Courses" / "Fizyka"
    course.mkdir(parents=True)
    (course / "course.md").write_text("---\ntitle: Fizyka\nrepos: [me/fizyka-projekt]\n---\n")
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=vault))
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


def test_linked_repo_returns_fixture_status(
    api: TestClient, auth: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = install_fake_gh(tmp_path, monkeypatch)
    reply = api.get("/repos", headers=auth, params={"course": "Fizyka"})
    assert reply.status_code == 200
    [entry] = reply.json()
    assert (
        entry["repo"] == "me/fizyka-projekt" and entry["ci"] == "success" and entry["error"] is None
    )
    calls = len(recorded(log))
    api.get("/repos", headers=auth, params={"course": "Fizyka"})
    assert len(recorded(log)) == calls
    api.get("/repos", headers=auth, params={"course": "Fizyka", "refresh": "true"})
    assert len(recorded(log)) == calls * 2


def test_signed_out_gh_is_reported_per_repo_and_for_mine(
    api: TestClient, auth: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch, "auth")
    [entry] = api.get("/repos", headers=auth, params={"course": "Fizyka"}).json()
    assert entry["error"] == "gh_auth"
    mine = api.get("/repos/mine", headers=auth, params={"course": "Fizyka"})
    assert mine.status_code == 503 and mine.json()["detail"] == "gh_auth"


def test_link_and_unlink_edit_only_the_repos_key(
    api: TestClient, auth: dict, tmp_path: Path
) -> None:
    manifest = tmp_path / "vault" / "Courses" / "Fizyka" / "course.md"
    linked = api.post("/repos/link", headers=auth, json={"course": "Fizyka", "repo": "me/two"})
    assert linked.status_code == 200 and linked.json()["repos"] == ["me/fizyka-projekt", "me/two"]
    assert "title: Fizyka" in manifest.read_text()
    removed = api.delete(
        "/repos/link", headers=auth, params={"course": "Fizyka", "repo": "me/fizyka-projekt"}
    )
    assert removed.json()["repos"] == ["me/two"] and "title: Fizyka" in manifest.read_text()


def test_bad_names_and_unknown_courses(api: TestClient, auth: dict) -> None:
    bad = api.post("/repos/link", headers=auth, json={"course": "Fizyka", "repo": "me/x;ls"})
    assert bad.status_code == 422
    missing = api.post("/repos/link", headers=auth, json={"course": "Nope", "repo": "me/x"})
    assert missing.status_code == 404
    assert api.get("/repos", headers=auth, params={"course": "Nope"}).status_code == 404

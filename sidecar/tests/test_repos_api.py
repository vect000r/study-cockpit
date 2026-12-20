from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.settings import Settings
from cockpit.vault.course_repos import write_repos
from conftest import PORT, TOKEN
from gh_fakes import install_fake_gh, recorded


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
    assert [entry.name for entry in tmp_path.iterdir()] == ["course.md"]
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


def test_failed_write_leaves_no_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = tmp_path / "course.md"
    manifest.write_text("---\ntitle: A\n---\n")

    def broken(*_args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("cockpit.vault.course_repos.os.replace", broken)
    with pytest.raises(OSError):
        write_repos(manifest, ["me/one"])
    assert [entry.name for entry in tmp_path.iterdir()] == ["course.md"]
    assert manifest.read_text() == "---\ntitle: A\n---\n"

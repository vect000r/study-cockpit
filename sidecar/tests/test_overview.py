import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.flashcards.models import NewCard
from cockpit.flashcards.store import CardStore
from cockpit.integrations.gcal.deadlines import Deadline
from cockpit.integrations.gcal.tokens import GoogleError
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from gh_fakes import install_fake_gh


def write_source(folder: Path, index: int) -> None:
    (folder / f"doc-{index}.md").write_text(
        f"---\ndoc_id: {str(index) * 64}\ntitle: Doc {index}\nsource_file: d{index}.pdf\n"
        f"pages: 3\nparser: p\ningested_at: 2026-12-0{index}T10:00:00\n---\nBody\n"
    )


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    vault = tmp_path / "vault"
    course = vault / "Courses" / "Fizyka"
    for sub in ("Sources", "Chats", "Flashcards"):
        (course / sub).mkdir(parents=True)
    (course / "course.md").write_text("---\ntitle: Fizyka\nrepos: [me/fizyka-projekt]\n---\n")
    for index in range(1, 8):
        write_source(course / "Sources", index)
    for day, topic in (("2026-12-01", "ruch"), ("2026-12-05", "energia-i-praca")):
        (course / "Chats" / f"{day}-{topic}.md").write_text("---\nchat_id: x\n---\n")
    CardStore(vault, "Courses").add(
        "Fizyka", "Kinematyka", [NewCard(front="a", back="b"), NewCard(front="c", back="d")]
    )
    CardStore(vault, "Courses").add("Fizyka", "Dynamika", [NewCard(front="e", back="f")])
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data", vault_path=vault))
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


def stub_deadlines(api: TestClient, monkeypatch: pytest.MonkeyPatch, result) -> None:
    async def upcoming(*_args, **_kwargs):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(api.app.state.google, "connected", lambda: True)
    monkeypatch.setattr(api.app.state.deadlines, "upcoming", upcoming)


def deadline(title: str) -> Deadline:
    return Deadline(
        id=title,
        title=title,
        course="Fizyka",
        start="2099-01-01",
        all_day=True,
        link=None,
        repo_link=None,
    )


def get(api: TestClient, auth: dict, course: str = "Fizyka"):
    return api.get("/overview", headers=auth, params={"course": course})


def test_overview_gathers_every_part(
    api: TestClient, auth: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch)
    stub_deadlines(api, monkeypatch, [deadline(f"d{n}") for n in range(5)])
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "anki_sync.json").write_text(json.dumps({"Fizyka": "2026-12-20T10:00:00"}))
    body = get(api, auth).json()
    assert body["title"] == "Fizyka"
    assert body["sources"]["count"] == 7
    assert [item["title"] for item in body["sources"]["recent"]] == [
        f"Doc {n}" for n in range(7, 2, -1)
    ]
    assert [item["date"] for item in body["chats"]["recent"]] == ["2026-12-05", "2026-12-01"]
    assert body["chats"]["recent"][0]["title"] == "energia i praca"
    assert body["cards"] == {
        "total": 3,
        "decks": {"Kinematyka": 2, "Dynamika": 1},
        "synced_at": "2026-12-20T10:00:00",
        "error": None,
    }
    assert [item["title"] for item in body["deadlines"]["next"]] == ["d0", "d1", "d2"]
    assert [entry["repo"] for entry in body["repos"]["entries"]] == ["me/fizyka-projekt"]
    assert all(
        body[part]["error"] is None for part in ("sources", "chats", "cards", "deadlines", "repos")
    )


def test_deadlines_are_empty_when_google_is_not_connected(api: TestClient, auth: dict) -> None:
    body = get(api, auth).json()
    assert body["deadlines"] == {"next": [], "error": None}


def test_one_failing_part_does_not_break_the_others(
    api: TestClient, auth: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_gh(tmp_path, monkeypatch)
    stub_deadlines(api, monkeypatch, GoogleError("reauthorize"))

    def broken(*_args, **_kwargs):
        raise OSError("disk")

    monkeypatch.setattr("cockpit.api.routes.overview.course_sources", broken)
    body = get(api, auth).json()
    assert body["deadlines"]["error"] == "reauthorize" and body["deadlines"]["next"] == []
    assert body["sources"]["error"] == "failed" and body["sources"]["count"] == 0
    assert body["cards"]["total"] == 3 and body["chats"]["error"] is None
    assert len(body["repos"]["entries"]) == 1


def test_repos_part_can_fail_on_its_own(
    api: TestClient, auth: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args, **_kwargs):
        raise RuntimeError("gh exploded")

    monkeypatch.setattr("cockpit.api.routes.overview.linked_status", broken)
    body = get(api, auth).json()
    assert body["repos"] == {"entries": [], "error": "failed"}
    assert body["sources"]["count"] == 7


def test_unknown_course_is_404_and_needs_the_token(api: TestClient, auth: dict) -> None:
    assert get(api, auth, "Nope").status_code == 404
    assert api.get("/overview", params={"course": "Fizyka"}).status_code in {401, 403}

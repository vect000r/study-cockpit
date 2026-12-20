import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.settings import Settings
from conftest import PORT, TOKEN


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data"), "fake_converters:Picky")
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


@pytest.fixture
def course(api: TestClient, auth: dict[str, str], tmp_path: Path) -> str:
    vault = tmp_path / "vault"
    vault.mkdir()
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    api.post("/courses", headers=auth, json={"name": "Physics"})
    return "Physics"


def make_file(tmp_path: Path, name: str, content: str) -> str:
    folder = tmp_path / "inbox"
    folder.mkdir(exist_ok=True)
    path = folder / name
    path.write_text(content, encoding="utf-8")
    return str(path)


def event_states(api: TestClient, auth: dict[str, str]) -> list[tuple[str, str]]:
    body = api.get("/ingest/events", params={"until_idle": "true"}, headers=auth).text
    frames = [line[6:] for line in body.splitlines() if line.startswith("data: ")]
    return [(json.loads(frame)["file_name"], json.loads(frame)["state"]) for frame in frames]


def wait_idle(api: TestClient, auth: dict[str, str]) -> list[dict]:
    for _ in range(120):
        jobs = api.get("/ingest/jobs", headers=auth).json()
        if jobs and all(job["state"] in ("done", "failed") for job in jobs):
            return jobs
        time.sleep(0.5)
    raise AssertionError("jobs did not finish")


def test_two_files_import_in_order_and_become_sources(api, auth, course, tmp_path):
    first = make_file(tmp_path, "first.pdf", "one")
    second = make_file(tmp_path, "second.pdf", "two")
    response = api.post("/ingest", headers=auth, json={"course": course, "paths": [first, second]})
    assert response.status_code == 202
    assert len(response.json()["job_ids"]) == 2
    states = event_states(api, auth)
    assert [name for name, state in states if state == "running"] == ["first.pdf", "second.pdf"]
    assert states.index(("first.pdf", "done")) < states.index(("second.pdf", "running"))
    jobs = wait_idle(api, auth)
    assert [job["state"] for job in jobs] == ["done", "done"]
    listed = api.get("/sources", params={"course": course}, headers=auth).json()
    assert sorted(item["slug"] for item in listed) == ["first", "second"]
    detail = api.get(f"/sources/{jobs[0]['doc_id']}", headers=auth).json()
    assert detail["course"] == course
    assert detail["pages"] == 2


def test_failure_reports_a_code_and_no_exception_text(api, auth, course, tmp_path):
    bad = make_file(tmp_path, "bad.pdf", "x")
    good = make_file(tmp_path, "good.pdf", "y")
    api.post("/ingest", headers=auth, json={"course": course, "paths": [bad, good]})
    jobs = wait_idle(api, auth)
    assert [job["state"] for job in jobs] == ["failed", "done"]
    assert jobs[0]["error_code"] == "conversion_failed"
    assert str(tmp_path) not in json.dumps(jobs)


def test_unknown_course_and_bad_paths_are_rejected(api, auth, course, tmp_path):
    real = make_file(tmp_path, "a.pdf", "x")
    assert (
        api.post("/ingest", headers=auth, json={"course": "Nope", "paths": [real]}).status_code
        == 404
    )
    assert (
        api.post("/ingest", headers=auth, json={"course": "../x", "paths": [real]}).status_code
        == 404
    )
    for paths in (
        [],
        ["relative.pdf"],
        [str(tmp_path / "missing.pdf")],
        [make_file(tmp_path, "a.exe", "x")],
    ):
        response = api.post("/ingest", headers=auth, json={"course": course, "paths": paths})
        assert response.status_code == 422


@pytest.mark.usefixtures("course")
def test_sources_reject_unknown_course_and_ids(api, auth):
    assert api.get("/sources", params={"course": "Nope"}, headers=auth).status_code == 404
    assert api.get("/sources/" + "0" * 64, headers=auth).status_code == 404


def test_unknown_source_is_404_when_courses_dir_is_missing(api, auth, tmp_path):
    vault = tmp_path / "empty"
    vault.mkdir()
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    assert api.get("/sources/" + "a" * 64, headers=auth).status_code == 404

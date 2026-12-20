from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.config.store import Config, ConfigStore
from cockpit.settings import Settings
from conftest import PORT, TOKEN


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def api(data_dir: Path) -> TestClient:
    app = create_app(TOKEN, PORT, Settings(data_dir=data_dir))
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


def test_config_round_trip_is_utf8_and_atomic(data_dir: Path, tmp_path: Path) -> None:
    store = ConfigStore(data_dir)
    assert store.load() == Config()
    config = Config(vault_path=tmp_path / "Zeszyt łączności", search_everything=True)
    store.save(config)
    assert store.load() == config
    assert "łączności" in (data_dir / "config.json").read_text(encoding="utf-8")
    assert [entry.name for entry in data_dir.iterdir()] == ["config.json"]


def test_config_api_validates_vault_path(
    api: TestClient, auth: dict[str, str], tmp_path: Path
) -> None:
    missing = api.put("/config", headers=auth, json={"vault_path": str(tmp_path / "nope")})
    assert missing.status_code == 422
    api.put("/config", headers=auth, json={"vault_path": str(tmp_path)})
    assert api.get("/config", headers=auth).json()["vault_path"] == str(tmp_path)


def test_courses_api(api: TestClient, auth: dict[str, str], tmp_path: Path) -> None:
    assert api.get("/courses", headers=auth).status_code == 409
    vault = tmp_path / "vault"
    vault.mkdir()
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    assert api.get("/courses", headers=auth).json() == []
    assert api.post("/courses", headers=auth, json={"name": "Algebra"}).status_code == 201
    assert api.post("/courses", headers=auth, json={"name": "Algebra"}).status_code == 409
    for name in ["../x", "con", "a/b"]:
        assert api.post("/courses", headers=auth, json={"name": name}).status_code == 422
    assert [item["title"] for item in api.get("/courses", headers=auth).json()] == ["Algebra"]
    assert (vault / "Courses" / "Algebra" / "Sources").is_dir()


def test_put_keeps_stored_study_calendar_id(api: TestClient, data_dir: Path, auth) -> None:
    ConfigStore(data_dir).save(Config(study_calendar_id="stored"))
    api.put("/config", json={"courses_dir": "Courses"}, headers=auth)
    api.put("/config", json={"courses_dir": "Courses", "study_calendar_id": "other"}, headers=auth)
    assert api.get("/config", headers=auth).json()["study_calendar_id"] == "stored"


def test_put_keeps_stored_read_calendars(api: TestClient, data_dir: Path, auth) -> None:
    ConfigStore(data_dir).save(Config(read_calendars=["a", "b"]))
    api.put("/config", json={"courses_dir": "Courses", "read_calendars": ["x"]}, headers=auth)
    assert api.get("/config", headers=auth).json()["read_calendars"] == ["a", "b"]

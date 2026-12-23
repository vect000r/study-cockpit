import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.index.embedder import HashEmbedder
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from vault_files import make_vault


def test_rebuild_status_and_search(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data"))
    api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")
    auth = {"Authorization": f"Bearer {TOKEN}"}
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    assert api.post("/index/rebuild", headers=auth).status_code == 202
    for _ in range(60):
        status = api.get("/index/status", headers=auth).json()
        if status["state"] == "idle" and status["documents"] == 3:
            break
        time.sleep(0.2)
    assert status["documents"] == 3 and not status["stale"]
    hits = api.post("/search", headers=auth, json={"query": "kwas solny", "scope": ["Chemia"]})
    assert hits.json()[0]["course"] == "Chemia"
    bad = api.post("/search", headers=auth, json={"query": "x", "scope": ["Nope"]})
    assert bad.status_code == 422


def test_finished_ingest_is_indexed(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    api = TestClient(
        create_app(TOKEN, PORT, settings, "fake_converters:Fake"),
        base_url=f"http://127.0.0.1:{PORT}",
    )
    auth = {"Authorization": f"Bearer {TOKEN}"}
    vault = tmp_path / "vault"
    vault.mkdir()
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    api.post("/courses", headers=auth, json={"name": "Fizyka"})
    note = tmp_path / "wyklad.md"
    note.write_text("x", encoding="utf-8")
    api.post("/ingest", headers=auth, json={"course": "Fizyka", "paths": [str(note)]})
    for _ in range(60):
        status = api.get("/index/status", headers=auth).json()
        if status["documents"] == 1 and status["chunks"] >= 1:
            break
        time.sleep(0.2)
    assert status["documents"] == 1 and status["chunks"] >= 1
    hits = api.post("/search", headers=auth, json={"query": "entropii"}).json()
    assert hits[0]["course"] == "Fizyka"


def test_status_reports_running_during_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()

    class SlowEmbedder(HashEmbedder):
        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            release.wait(timeout=10)
            return super().embed_documents(texts)

    monkeypatch.setattr("cockpit.api.app.OnnxEmbedder", lambda _m, dim, _b, _c: SlowEmbedder(dim))
    vault = make_vault(tmp_path)
    api = TestClient(
        create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data")),
        base_url=f"http://127.0.0.1:{PORT}",
    )
    auth = {"Authorization": f"Bearer {TOKEN}"}
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    assert api.post("/index/rebuild", headers=auth).status_code == 202
    assert api.get("/index/status", headers=auth).json()["state"] == "running"
    assert api.post("/index/rebuild", headers=auth).status_code == 409
    release.set()
    for _ in range(60):
        if api.get("/index/status", headers=auth).json()["state"] == "idle":
            break
        time.sleep(0.2)
    assert api.get("/index/status", headers=auth).json()["documents"] == 3


def test_rebuild_indexes_notes(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    note = vault / "Courses" / "Chemia" / "notatka.md"
    note.write_text("# Etanol\n\nAlkohol etylowy rozpuszcza tluszcze.", encoding="utf-8")
    api = TestClient(
        create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data")),
        base_url=f"http://127.0.0.1:{PORT}",
    )
    auth = {"Authorization": f"Bearer {TOKEN}"}
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    api.post("/index/rebuild", headers=auth)
    for _ in range(60):
        status = api.get("/index/status", headers=auth).json()
        if status["state"] == "idle" and status["documents"] == 4:
            break
        time.sleep(0.2)
    assert status["documents"] == 4
    hits = api.post("/search", headers=auth, json={"query": "etylowy"}).json()
    assert hits[0]["title"] == "notatka" and hits[0]["course"] == "Chemia"

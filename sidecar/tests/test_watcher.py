import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.config.store import Config
from cockpit.index.embedder import HashEmbedder
from cockpit.index.search import search
from cockpit.index.service import IndexService
from cockpit.index.watcher import Debouncer, is_ignored
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from vault_files import make_vault


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_debouncer_batches_until_quiet() -> None:
    clock, batches = Clock(), []
    debouncer = Debouncer(batches.append, 2.0, clock)
    debouncer.add(Path("a"))
    clock.now = 1.5
    debouncer.add(Path("b"), Path("a"))
    clock.now = 3.0
    assert not debouncer.flush_due() and batches == []
    clock.now = 3.6
    assert debouncer.flush_due()
    assert batches == [{Path("a"), Path("b")}]
    assert not debouncer.flush_due()


def test_ignored_paths(tmp_path: Path) -> None:
    ignored = [".cockpit/x.md", ".obsidian/y.md", "Courses/A/n.md.tmp", "Courses/A/.~n.md"]
    assert all(is_ignored(tmp_path / relative, tmp_path) for relative in ignored)
    assert not is_ignored(tmp_path / "Courses/A/n.md", tmp_path)
    assert is_ignored(tmp_path.parent / "elsewhere.md", tmp_path)


def wait_for(check, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.1)
    return False


@pytest.mark.slow
def test_edit_and_delete_reach_the_index(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    settings = Settings(data_dir=tmp_path / "data", watch_debounce=0.3)
    service = IndexService(settings, lambda: Config(vault_path=vault), lambda _m: HashEmbedder())
    service.rebuild()
    assert wait_for(lambda: service.state == "idle" and service.total == 3)
    store, embedder, _ = service.open()
    known = {"Fizyka", "Chemia", "Biologia"}
    note = vault / "Courses" / "Chemia" / "notatka.md"
    service.start_watching()
    try:
        note.write_text("# Etanol\n\nAlkohol etylowy rozpuszcza tluszcze.", encoding="utf-8")
        assert wait_for(lambda: bool(search(store, embedder, "etylowy", ["Chemia"], known)))
        note.write_text("# Etanol\n\nZmieniona tresc o glukozie.", encoding="utf-8")
        assert wait_for(
            lambda: "glukozie" in search(store, embedder, "glukozie", None, known)[0].text
        )
        note.unlink()
        assert wait_for(
            lambda: (
                not any(
                    "glukozie" in hit.text
                    for hit in search(store, embedder, "glukozie", None, known)
                )
            )
        )
    finally:
        service.stop_watching()


def test_startup_scan_adds_changed_and_drops_missing_notes(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    settings = Settings(data_dir=tmp_path / "data")
    service = IndexService(settings, lambda: Config(vault_path=vault), lambda _m: HashEmbedder())
    first = vault / "Courses" / "Fizyka" / "a.md"
    second = vault / "Courses" / "Fizyka" / "b.md"
    first.write_text("# A\n\nplazma", encoding="utf-8")
    second.write_text("# B\n\nkwarki", encoding="utf-8")
    service.sync_notes()
    assert service.status().documents == 2
    second.unlink()
    first.write_text("# A\n\nplazma i gluony", encoding="utf-8")
    service.sync_notes()
    assert service.status().documents == 1
    store, embedder, _ = service.open()
    hits = search(store, embedder, "gluony", None, {"Fizyka", "Chemia", "Biologia"})
    assert "gluony" in hits[0].text


def test_failed_batch_is_kept_and_retried() -> None:
    clock, batches, attempts = Clock(), [], []

    def deliver(batch: set[Path]) -> None:
        attempts.append(batch)
        if len(attempts) == 1:
            raise OSError
        batches.append(batch)

    debouncer = Debouncer(deliver, 2.0, clock)
    debouncer.add(Path("a"))
    clock.now = 3.0
    with pytest.raises(OSError):
        debouncer.flush_due()
    debouncer.add(Path("b"))
    clock.now = 6.0
    assert debouncer.flush_due()
    assert batches == [{Path("a"), Path("b")}]


def test_watcher_follows_vault_changes(tmp_path: Path) -> None:
    first, second = make_vault(tmp_path / "one"), make_vault(tmp_path / "two")
    current = {"vault": None}
    settings = Settings(data_dir=tmp_path / "data")
    service = IndexService(
        settings, lambda: Config(vault_path=current["vault"]), lambda _m: HashEmbedder()
    )
    assert not service.refresh_watching()
    assert not service.start_watching() and service.watcher is None
    try:
        current["vault"] = first
        assert service.refresh_watching() and service.watcher.vault == first
        kept = service.watcher
        assert service.refresh_watching() and service.watcher is kept
        current["vault"] = second
        assert service.refresh_watching() and service.watcher.vault == second
        current["vault"] = None
        assert not service.refresh_watching() and service.watcher is None
    finally:
        service.stop_watching()


def test_config_update_starts_requested_watcher(tmp_path: Path) -> None:
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data"))
    api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")
    auth = {"Authorization": f"Bearer {TOKEN}"}
    vault = make_vault(tmp_path)
    api.put("/config", headers=auth, json={"vault_path": str(vault)})
    assert app.state.index.watcher is None
    app.state.index.stop_watching()
    app.state.index.start_watching()
    other = make_vault(tmp_path / "other")
    try:
        api.put("/config", headers=auth, json={"vault_path": str(other)})
        assert app.state.index.watcher.vault == other
    finally:
        app.state.index.stop_watching()


def test_missing_vault_folder_does_not_crash_watching(tmp_path: Path) -> None:
    missing = tmp_path / "gone" / "vault"
    settings = Settings(data_dir=tmp_path / "data")
    service = IndexService(settings, lambda: Config(vault_path=missing), lambda _m: HashEmbedder())
    try:
        assert not service.start_watching() and service.watcher is None
        make_vault(tmp_path / "gone")
        assert service.refresh_watching() and service.watcher.vault == missing
    finally:
        service.stop_watching()

import time
from pathlib import Path

import pytest

from cockpit.ingest.models import IngestError
from cockpit.ingest.worker import run_in_child
from cockpit.settings import Settings


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


def test_timeout_kills_the_child(settings, tmp_path, monkeypatch):
    heartbeat = tmp_path / "heartbeat"
    monkeypatch.setenv("FAKE_HEARTBEAT", str(heartbeat))
    started = time.monotonic()
    with pytest.raises(IngestError, match="timed out") as caught:
        run_in_child("fake_converters:Sleeper", settings, tmp_path / "a.pdf", False, 3)
    assert caught.value.code == "timeout"
    assert time.monotonic() - started < 30
    last = heartbeat.read_text(encoding="utf-8")
    time.sleep(0.5)
    assert heartbeat.read_text(encoding="utf-8") == last


def test_child_errors_become_ingest_errors(settings, tmp_path):
    with pytest.raises(IngestError, match="RuntimeError") as caught:
        run_in_child("fake_converters:Crasher", settings, tmp_path / "a.pdf", False, 60)
    assert caught.value.code == "conversion_failed"
    assert "exploded" not in str(caught.value)

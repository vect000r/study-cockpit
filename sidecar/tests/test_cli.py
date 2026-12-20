import json
import signal
import subprocess
import sys

import httpx
import pytest

from cockpit import cli
from cockpit.settings import Settings

START = [sys.executable, "-c", "from cockpit.cli import app; app()", "serve"]


@pytest.fixture
def server():
    process = subprocess.Popen(
        START, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    )
    ready = json.loads(process.stdout.readline())
    yield process, ready
    if process.poll() is None:
        process.kill()
    process.wait()
    process.stdout.close()
    process.stdin.close()


def test_the_ready_line_is_json_with_port_and_token(server):
    _process, ready = server

    assert ready["event"] == "ready"
    assert 0 < ready["port"] < 65536
    assert len(ready["token"]) >= 43


def test_the_server_answers_with_the_printed_token(server):
    _process, ready = server
    base = f"http://127.0.0.1:{ready['port']}"
    headers = {"Authorization": f"Bearer {ready['token']}"}

    assert httpx.get(f"{base}/health").status_code == 200
    assert httpx.get(f"{base}/other").status_code == 401
    assert httpx.get(f"{base}/other", headers=headers).status_code == 404
    assert httpx.get(f"{base}/health", headers={"Host": "evil.example"}).status_code == 400


def test_the_server_exits_when_stdin_closes(server):
    process, _ready = server

    process.stdin.close()

    assert process.wait(timeout=15) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM is POSIX only")
def test_the_server_exits_on_sigterm(server):
    process, _ready = server

    process.send_signal(signal.SIGTERM)

    assert process.wait(timeout=15) in (0, -signal.SIGTERM)


def test_each_launch_gets_a_new_token():
    tokens = set()
    for _ in range(2):
        process = subprocess.Popen(
            START, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        tokens.add(json.loads(process.stdout.readline())["token"])
        process.stdin.close()
        process.wait(timeout=15)
        process.stdout.close()

    assert len(tokens) == 2


def test_settings_read_the_prefixed_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("COCKPIT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("COCKPIT_VAULT_PATH", str(tmp_path / "vault"))
    monkeypatch.setenv("COCKPIT_LOG_LEVEL", "debug")

    settings = Settings()

    assert settings.data_dir == tmp_path
    assert settings.vault_path == tmp_path / "vault"
    assert settings.log_level == "debug"


def test_the_host_cannot_be_changed(monkeypatch):
    monkeypatch.setenv("COCKPIT_HOST", "0.0.0.0")

    with pytest.raises(ValueError):
        Settings()


def test_the_mcp_stub_does_nothing_yet():
    assert cli.mcp_stub() is None

import json
import signal
import subprocess
import sys

import httpx
import pytest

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
    ready = server[1]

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
    process = server[0]
    process.stdin.close()

    assert process.wait(timeout=15) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM is POSIX only")
def test_the_server_exits_on_sigterm(server):
    process = server[0]
    process.send_signal(signal.SIGTERM)

    assert process.wait(timeout=15) in (0, -signal.SIGTERM)


def test_settings_read_the_prefixed_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("COCKPIT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("COCKPIT_LOG_LEVEL", "debug")

    settings = Settings()

    assert settings.data_dir == tmp_path
    assert settings.log_level == "debug"

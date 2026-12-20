import os
import stat
import sys
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from cockpit import setup_checks
from cockpit.api.app import create_app
from cockpit.config.store import Config, ConfigStore
from cockpit.settings import Settings
from conftest import PORT, TOKEN

WINDOWS = sys.platform == "win32"


def fake_binary(
    directory: Path, name: str, exit_code: int = 0, delay: int = 0, out: str = ""
) -> None:
    if WINDOWS:
        lines = ["@echo off", f"echo {out}"]
        if delay:
            lines.append(f"ping -n {delay + 1} 127.0.0.1 >nul")
        lines.append(f"exit /b {exit_code}")
        (directory / f"{name}.cmd").write_text("\r\n".join(lines) + "\r\n")
        return
    script = directory / name
    sleep = f"/bin/sleep {delay}\n" if delay else ""
    script.write_text(f"#!/bin/sh\necho '{out}'\n{sleep}exit {exit_code}\n")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)


@pytest.fixture
def bin_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "bin"
    directory.mkdir()
    system = os.environ.get("SYSTEMROOT", "") + r"\System32"
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{system}" if WINDOWS else str(directory))
    return directory


def test_claude_present_reports_version_and_plan_note(bin_dir: Path) -> None:
    fake_binary(bin_dir, "claude", out="2.1.0 (Claude Code)")
    result = setup_checks.check_claude()
    assert result.ok
    assert "2.1.0" in result.detail
    assert result.info == setup_checks.CLAUDE_PLAN_NOTE
    assert result.hint is None


@pytest.mark.usefixtures("bin_dir")
def test_claude_missing_gives_the_hint() -> None:
    result = setup_checks.check_claude()
    assert not result.ok
    assert result.hint == setup_checks.CLAUDE_HINT


def test_claude_non_zero_exit_fails(bin_dir: Path) -> None:
    fake_binary(bin_dir, "claude", exit_code=3)
    assert not setup_checks.check_claude().ok


def test_claude_timeout_fails(bin_dir: Path) -> None:
    fake_binary(bin_dir, "claude", delay=3)
    assert not setup_checks.check_claude(timeout=0.3).ok


def test_gh_signed_in(bin_dir: Path) -> None:
    fake_binary(bin_dir, "gh")
    assert setup_checks.check_gh().ok


@pytest.mark.usefixtures("bin_dir")
def test_gh_missing() -> None:
    result = setup_checks.check_gh()
    assert not result.ok
    assert result.hint == setup_checks.GH_HINT


def test_gh_installed_but_not_signed_in(bin_dir: Path) -> None:
    fake_binary(bin_dir, "gh", exit_code=1)
    assert not setup_checks.check_gh().ok


def test_gh_timeout_fails(bin_dir: Path) -> None:
    fake_binary(bin_dir, "gh", delay=3)
    assert not setup_checks.check_gh(timeout=0.3).ok


def test_gh_output_is_not_stored(bin_dir: Path) -> None:
    fake_binary(bin_dir, "gh", out="logged in as someone token-abc")
    assert "token-abc" not in setup_checks.check_gh().model_dump_json()


@respx.mock
def test_anki_answers() -> None:
    route = respx.post(setup_checks.ANKI_URL).mock(
        return_value=httpx.Response(200, json={"result": 6, "error": None})
    )
    result = setup_checks.check_anki()
    assert result.ok
    assert route.calls.last.request.read() == b'{"action":"version","version":6}'


@respx.mock
def test_anki_unreachable() -> None:
    respx.post(setup_checks.ANKI_URL).mock(side_effect=httpx.ConnectError("closed"))
    result = setup_checks.check_anki()
    assert not result.ok
    assert result.hint == setup_checks.ANKI_HINT


@respx.mock
def test_anki_timeout_and_bad_body() -> None:
    respx.post(setup_checks.ANKI_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    assert not setup_checks.check_anki().ok
    respx.post(setup_checks.ANKI_URL).mock(return_value=httpx.Response(200, text="nope"))
    assert not setup_checks.check_anki().ok


def test_vault_checks(tmp_path: Path) -> None:
    assert setup_checks.check_vault(tmp_path).ok
    assert not setup_checks.check_vault(None).ok
    assert not setup_checks.check_vault(tmp_path / "missing").ok


def test_models_missing_and_present(tmp_path: Path) -> None:
    hub, docling = tmp_path / "hub", tmp_path / "docling"
    missing = setup_checks.check_models("Qwen/Qwen3-Embedding-0.6B", hub, docling)
    assert not missing.ok
    assert missing.hint == setup_checks.MODELS_HINT
    (hub / "models--Qwen--Qwen3-Embedding-0.6B" / "snapshots" / "abc").mkdir(parents=True)
    (docling / "layout").mkdir(parents=True)
    assert setup_checks.check_models("Qwen/Qwen3-Embedding-0.6B", hub, docling).ok


@pytest.mark.usefixtures("bin_dir")
def test_setup_status_route_lists_every_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    vault = tmp_path / "vault"
    vault.mkdir()
    ConfigStore(data_dir).save(Config(vault_path=vault))
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    monkeypatch.setenv("DOCLING_ARTIFACTS_PATH", str(tmp_path / "docling"))
    app = create_app(TOKEN, PORT, Settings(data_dir=data_dir))
    with respx.mock:
        respx.post(setup_checks.ANKI_URL).mock(side_effect=httpx.ConnectError("closed"))
        api = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")
        response = api.get("/setup/status", headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 200
    by_id = {item["id"]: item for item in response.json()}
    assert list(by_id) == ["vault", "claude", "anki", "gh", "models"]
    assert by_id["vault"]["ok"]
    assert not by_id["claude"]["ok"]
    assert by_id["claude"]["hint"] == setup_checks.CLAUDE_HINT

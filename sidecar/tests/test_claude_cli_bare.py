import asyncio
import json
import logging
import os
import sys
from pathlib import Path

import pytest

from cockpit.llm.backend import ErrorEvent, Final
from cockpit.llm.claude_cli import ClaudeCliBackend, build_argv
from cockpit.settings import Settings
from llm_fixtures import KEY
from test_claude_run import Run

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="fake claude is a POSIX script")

LOCK_DOWN = [
    "--strict-mcp-config",
    "--mcp-config",
    "--permission-mode",
    "--tools",
    "--allowedTools",
]


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return Run(tmp_path, monkeypatch)


def backend(run: Run, mode: str, key: str | None = KEY, **settings) -> ClaudeCliBackend:
    return ClaudeCliBackend(
        Settings(data_dir=run.out, **settings), lambda: run.vault, None, lambda: mode, lambda: key
    )


async def collect(target: ClaudeCliBackend) -> list:
    return [event async for event in target.start("pytanie", None, None)]


def test_argv_adds_bare_and_budget_only_when_asked():
    plain = build_argv("claude", Path("m.json"), None, None)
    assert "--bare" not in plain and "--max-budget-usd" not in plain
    argv = build_argv("claude", Path("m.json"), None, None, bare=True, max_budget=1.5)
    assert "--bare" in argv and argv[argv.index("--max-budget-usd") + 1] == "1.5"
    assert all(flag in argv for flag in LOCK_DOWN)


def test_api_key_mode_passes_bare_and_key_only_in_child_env(run, caplog):
    caplog.set_level(logging.DEBUG)
    events = asyncio.run(collect(backend(run, "api_key", chat_max_budget_usd=2)))
    record = run.record()
    assert isinstance(events[-1], Final)
    assert "--bare" in record["argv"] and all(flag in record["argv"] for flag in LOCK_DOWN)
    assert record["argv"][record["argv"].index("--max-budget-usd") + 1] == "2.0"
    assert record["env"]["ANTHROPIC_API_KEY"] == KEY
    assert KEY not in json.dumps(record["argv"]) + json.dumps(record["config"])
    assert KEY not in Path(record["config_path"]).parent.as_posix() + caplog.text
    assert "ANTHROPIC_API_KEY" not in os.environ


def test_plan_mode_never_sets_the_key_and_keeps_user_environment(run, monkeypatch):
    asyncio.run(collect(backend(run, "plan")))
    record = run.record()
    assert "--bare" not in record["argv"] and "ANTHROPIC_API_KEY" not in record["env"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "user-own-value")
    asyncio.run(collect(backend(run, "plan")))
    assert run.record()["env"]["ANTHROPIC_API_KEY"] == "user-own-value"


def test_api_key_mode_without_key_is_an_error_code(run):
    assert asyncio.run(collect(backend(run, "api_key", key=None))) == [
        ErrorEvent(code="api_key_missing")
    ]


def test_test_route_reports_ok_and_codes(run, llm_client, auth):
    client = llm_client
    client.put("/config", headers=auth, json={"vault_path": str(run.vault), "llm_mode": "api_key"})
    assert client.post("/llm/test", headers=auth).json() == {"ok": False, "code": "api_key_missing"}
    client.put("/llm/api-key", headers=auth, json={"key": KEY})
    assert client.post("/llm/test", headers=auth).json() == {"ok": True, "code": None}
    assert KEY not in client.post("/llm/test", headers=auth).text

import asyncio
import json
import os
import stat
import sys
from pathlib import Path

import psutil
import pytest

from cockpit.llm.backend import ErrorEvent, Final, TextDelta
from cockpit.llm.claude_cli import ClaudeCliBackend, RunLimiter
from cockpit.settings import Settings
from test_stream import FIXTURES, parse

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="fake claude is a POSIX script")


class Run:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.out = tmp_path / "out"
        self.out.mkdir()
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        wrapper = bin_dir / "claude"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FIXTURES}/fake_claude.py" "$@"\n')
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
        monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv("FAKE_CLAUDE_OUT", str(self.out))
        monkeypatch.setenv("FAKE_CLAUDE_FIXTURE", str(FIXTURES / "stream_answer.jsonl"))
        monkeypatch.setattr("cockpit.llm.claude_cli.max_turns_support", {})
        self.vault = tmp_path / "vault"
        self.vault.mkdir()

    def backend(self, **settings) -> ClaudeCliBackend:
        return ClaudeCliBackend(Settings(data_dir=self.out, **settings), lambda: self.vault)

    def record(self) -> dict:
        return json.loads((self.out / "record.json").read_text(encoding="utf-8"))


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    return Run(tmp_path, monkeypatch)


async def collect(backend: ClaudeCliBackend, prompt: str = "pytanie?", session: str | None = None):
    return [event async for event in backend.start(prompt, ["Fizyka"], session)]


def test_events_argv_stdin_environment_and_cleanup(run: Run) -> None:
    before = dict(os.environ)
    events = asyncio.run(collect(run.backend(), "sekret pytanie", "s-9"))
    record = run.record()
    assert events == parse("stream_answer.jsonl")
    argv = record["argv"]
    assert "sekret pytanie" not in " ".join(argv) and record["stdin"] == "sekret pytanie"
    assert argv[argv.index("--resume") + 1] == "s-9" and "--max-turns" in argv
    assert record["cwd_entries"] == [] and record["config_mode"] == 0o600
    assert record["config"]["mcpServers"]["cockpit"]["args"][-2:] == ["--scope", "Fizyka"]
    assert not Path(record["config_path"]).exists()
    shell_added = {"PWD", "OLDPWD", "SHLVL", "_"}
    passed = {key: value for key, value in record["env"].items() if key not in shell_added}
    assert passed == {key: value for key, value in before.items() if key not in shell_added}


def test_probe_failure_omits_max_turns_and_counts_tool_calls(
    run: Run, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_HELP_EXIT", "2")
    monkeypatch.setenv("FAKE_CLAUDE_FIXTURE", str(FIXTURES / "stream_tools.jsonl"))
    events = asyncio.run(collect(run.backend(chat_max_turns=2)))
    assert "--max-turns" not in run.record()["argv"]
    assert events[-1] == ErrorEvent(code="max_turns")


def test_credits_and_failures_map_to_codes(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_FIXTURE", str(FIXTURES / "stream_credits.jsonl"))
    assert asyncio.run(collect(run.backend())) == [ErrorEvent(code="usage_limit")]
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "fail")
    assert asyncio.run(collect(run.backend())) == [ErrorEvent(code="claude_failed")]


def test_missing_binary_and_rate_limit(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    backend = ClaudeCliBackend(Settings(data_dir=run.out), lambda: run.vault, RunLimiter(0))
    assert asyncio.run(collect(backend)) == [ErrorEvent(code="rate_limited")]
    monkeypatch.setenv("PATH", str(run.out))
    assert asyncio.run(collect(run.backend())) == [ErrorEvent(code="claude_missing")]


def child_is_gone(run: Run) -> bool:
    pid = int((run.out / "child.pid").read_text(encoding="utf-8"))
    return not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE


def test_timeout_kills_the_process_tree(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "hang")
    events = asyncio.run(collect(run.backend(chat_timeout_seconds=1.5)))
    assert events[-1] == ErrorEvent(code="timeout") and isinstance(events[0], TextDelta)
    assert child_is_gone(run)


def test_cancel_stops_the_stream_and_the_tree(run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "hang")
    backend = run.backend()

    async def scenario() -> list:
        seen = []
        async for event in backend.start("q", None, None):
            seen.append(event)
            if isinstance(event, TextDelta):
                await asyncio.to_thread(backend.cancel)
        return seen

    events = asyncio.run(scenario())
    assert events[-1] == ErrorEvent(code="cancelled") and child_is_gone(run)
    assert not any(isinstance(event, Final) for event in events)

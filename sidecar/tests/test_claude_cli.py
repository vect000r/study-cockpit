import json
import os
import stat
import sys
from pathlib import Path

import pytest

from cockpit.llm import claude_cli
from cockpit.llm.claude_cli import ALLOWED_TOOLS, RunLimiter, build_argv, write_mcp_config

REQUIRED = ["--strict-mcp-config", "--mcp-config", "--permission-mode", "dontAsk", "--tools"]


@pytest.mark.parametrize("max_turns", [None, 12])
@pytest.mark.parametrize("session", [None, "s-1"])
def test_lock_down_flags_are_always_present(max_turns: int | None, session: str | None) -> None:
    argv = build_argv("claude", Path("mcp.json"), max_turns, session)
    assert all(flag in argv for flag in REQUIRED)
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert argv[argv.index("--setting-sources") + 1] == "user"
    allowed = argv[argv.index("--allowedTools") + 1 : argv.index("--permission-mode")]
    assert tuple(allowed) == ALLOWED_TOOLS
    assert ("--max-turns" in argv) == (max_turns is not None)
    assert ("--resume" in argv) == (session is not None)
    assert argv[0] == "claude" and "-p" in argv


def test_missing_binary_and_windows_shim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: None)
    assert claude_cli.locate_claude() == (None, "claude_missing")
    monkeypatch.setattr("shutil.which", lambda _name: "C:\\bin\\claude.cmd")
    monkeypatch.setattr(claude_cli, "IS_WINDOWS", True)
    assert claude_cli.locate_claude() == (None, "claude_shim_unsupported")
    monkeypatch.setattr("shutil.which", lambda _name: "C:\\bin\\claude.exe")
    assert claude_cli.locate_claude() == ("C:\\bin\\claude.exe", None)


def test_mcp_config_content_and_mode(tmp_path: Path) -> None:
    vault = tmp_path / "va ult"
    path = write_mcp_config(tmp_path, vault, ["Fizyka", "Chemia"])
    document = path.read_text(encoding="utf-8")
    server = json.loads(document)["mcpServers"]["cockpit"]
    assert server["args"] == ["--vault", str(vault), "--scope", "Fizyka", "--scope", "Chemia"]
    if sys.platform != "win32":
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


@pytest.mark.parametrize("exit_code", [0, 2])
def test_max_turns_probe_is_cached_per_version(
    monkeypatch: pytest.MonkeyPatch, exit_code: int
) -> None:
    calls = []

    class Done:
        def __init__(self, code: int, out: str) -> None:
            self.returncode, self.stdout = code, out

    def fake_run(command: list[str], **_kwargs):
        calls.append(command[1:])
        return Done(exit_code, "9.9.9") if "--help" in command else Done(0, "9.9.9")

    monkeypatch.setattr(claude_cli, "max_turns_support", {})
    monkeypatch.setattr("subprocess.run", fake_run)
    assert claude_cli.probe_max_turns("claude") == (exit_code == 0)
    assert claude_cli.probe_max_turns("claude") == (exit_code == 0)
    assert calls.count(["--max-turns", "1", "--help"]) == 1


def test_limiter_blocks_concurrent_and_the_21st_run() -> None:
    now = [0.0]
    limiter = RunLimiter(20, lambda: now[0])
    assert limiter.acquire() and not limiter.acquire()
    limiter.release()
    for _ in range(19):
        assert limiter.acquire()
        limiter.release()
    assert not limiter.acquire()
    now[0] = 3601.0
    assert limiter.acquire()

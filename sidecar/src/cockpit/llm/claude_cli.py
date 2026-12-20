import json
import os
import shutil
import stat
import subprocess
import sys
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path

from cockpit.llm.prompts import CITATION_RULES

IS_WINDOWS = sys.platform == "win32"
SHIM_SUFFIXES = (".cmd", ".bat")
SERVER_NAME = "cockpit"
ALLOWED_TOOLS = tuple(
    f"mcp__{SERVER_NAME}__{tool}"
    for tool in ("search", "get_passage", "verify_quote", "list_scopes")
)
FLAGS = {
    "print": "-p",
    "output_format": "--output-format",
    "verbose": "--verbose",
    "partial": "--include-partial-messages",
    "tools": "--tools",
    "strict_mcp": "--strict-mcp-config",
    "mcp_config": "--mcp-config",
    "allowed_tools": "--allowedTools",
    "permission_mode": "--permission-mode",
    "setting_sources": "--setting-sources",
    "system_prompt": "--append-system-prompt",
    "max_turns": "--max-turns",
    "resume": "--resume",
}
PROBE_TIMEOUT_SECONDS = 15
HOUR_SECONDS = 3600
max_turns_support: dict[str, bool] = {}


def locate_claude() -> tuple[str | None, str | None]:
    binary = shutil.which("claude")
    if binary is None:
        return None, "claude_missing"
    if IS_WINDOWS and binary.lower().endswith(SHIM_SUFFIXES):
        return None, "claude_shim_unsupported"
    return binary, None


def probe_max_turns(binary: str) -> bool:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [binary, *arguments],
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_SECONDS,
            check=False,
        )

    try:
        version = run("--version").stdout.strip()
        if version not in max_turns_support:
            max_turns_support[version] = run(FLAGS["max_turns"], "1", "--help").returncode == 0
        return max_turns_support[version]
    except (OSError, subprocess.TimeoutExpired):
        return False


def build_argv(
    binary: str, mcp_config: Path, max_turns: int | None, session_id: str | None
) -> list[str]:
    argv = [
        binary,
        FLAGS["print"],
        FLAGS["output_format"],
        "stream-json",
        FLAGS["verbose"],
        FLAGS["partial"],
        FLAGS["tools"],
        "",
        FLAGS["strict_mcp"],
        FLAGS["mcp_config"],
        str(mcp_config),
        FLAGS["allowed_tools"],
        *ALLOWED_TOOLS,
        FLAGS["permission_mode"],
        "dontAsk",
        FLAGS["setting_sources"],
        "user",
        FLAGS["system_prompt"],
        CITATION_RULES,
    ]
    if max_turns is not None:
        argv += [FLAGS["max_turns"], str(max_turns)]
    if session_id:
        argv += [FLAGS["resume"], session_id]
    return argv


def mcp_command() -> str:
    found = shutil.which("cockpit-mcp")
    if found:
        return found
    return str(Path(sys.executable).parent / ("cockpit-mcp.exe" if IS_WINDOWS else "cockpit-mcp"))


def write_mcp_config(directory: Path, vault: Path, scope: list[str] | None) -> Path:
    args = ["--vault", str(vault)]
    for course in scope or []:
        args += ["--scope", course]
    document = {"mcpServers": {SERVER_NAME: {"command": mcp_command(), "args": args}}}
    path = directory / "mcp.json"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(document, stream)
    return path


class RunLimiter:
    def __init__(self, per_hour: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_hour = per_hour
        self.clock = clock
        self.starts: deque[float] = deque()
        self.running = False

    def acquire(self) -> bool:
        now = self.clock()
        while self.starts and now - self.starts[0] >= HOUR_SECONDS:
            self.starts.popleft()
        if self.running or len(self.starts) >= self.per_hour:
            return False
        self.running = True
        self.starts.append(now)
        return True

    def release(self) -> None:
        self.running = False

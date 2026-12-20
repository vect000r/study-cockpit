import asyncio
import contextlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import psutil

from cockpit.llm.backend import ChatEvent, ErrorEvent, Final, ToolCall
from cockpit.llm.modes import LlmMode, child_env
from cockpit.llm.prompts import CITATION_RULES
from cockpit.llm.stream import StreamParser
from cockpit.settings import Settings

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
    "bare": "--bare",
    "max_budget": "--max-budget-usd",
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
    binary: str,
    mcp_config: Path,
    max_turns: int | None,
    session_id: str | None,
    bare: bool = False,
    max_budget: float | None = None,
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
    if bare:
        argv.append(FLAGS["bare"])
    if max_budget is not None:
        argv += [FLAGS["max_budget"], str(max_budget)]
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


STDERR_TAIL_BYTES = 4096
STREAM_LINE_LIMIT = 16 * 1024 * 1024
TERMINATE_GRACE_SECONDS = 5


def kill_tree(pid: int) -> None:
    try:
        root = psutil.Process(pid)
        processes = [*root.children(recursive=True), root]
    except psutil.NoSuchProcess:
        return
    for process in processes:
        with contextlib.suppress(psutil.NoSuchProcess):
            process.terminate()
    _, alive = psutil.wait_procs(processes, timeout=TERMINATE_GRACE_SECONDS)
    for process in alive:
        with contextlib.suppress(psutil.NoSuchProcess):
            process.kill()


def failure_code(stderr: str) -> str:
    lowered = stderr.lower()
    if "log in" in lowered or "login" in lowered:
        return "not_signed_in"
    if "api key" in lowered or "x-api-key" in lowered:
        return "api_key_invalid"
    return "claude_failed"


class ClaudeCliBackend:
    def __init__(
        self,
        settings: Settings,
        vault: Callable[[], Path | None],
        limiter: RunLimiter | None = None,
        llm_mode: Callable[[], LlmMode] = lambda: "plan",
        api_key: Callable[[], str | None] = lambda: None,
    ) -> None:
        self.settings = settings
        self.vault = vault
        self.llm_mode = llm_mode
        self.api_key = api_key
        self.limiter = limiter or RunLimiter(settings.chat_runs_per_hour)
        self.process: asyncio.subprocess.Process | None = None
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True
        if self.process is not None and self.process.returncode is None:
            kill_tree(self.process.pid)

    async def start(
        self, prompt: str, scope: list[str] | None, session_id: str | None
    ) -> AsyncIterator[ChatEvent]:
        binary, problem = locate_claude()
        vault = self.vault()
        if problem or binary is None:
            yield ErrorEvent(code=problem or "claude_missing")
            return
        if vault is None:
            yield ErrorEvent(code="vault_missing")
            return
        env = None
        if self.llm_mode() == "api_key":
            key = self.api_key()
            if not key:
                yield ErrorEvent(code="api_key_missing")
                return
            env = child_env(key)
        if not self.limiter.acquire():
            yield ErrorEvent(code="rate_limited")
            return
        self.cancelled = False
        workdir = Path(tempfile.mkdtemp(prefix="cockpit-run-"))
        config_dir = Path(tempfile.mkdtemp(prefix="cockpit-mcp-"))
        try:
            turns = None
            if await asyncio.to_thread(probe_max_turns, binary):
                turns = self.settings.chat_max_turns
            config = write_mcp_config(config_dir, vault, scope)
            self.process = await asyncio.create_subprocess_exec(
                *build_argv(
                    binary,
                    config,
                    turns,
                    session_id,
                    bare=env is not None,
                    max_budget=self.settings.chat_max_budget_usd,
                ),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=workdir,
                env=env,
                limit=STREAM_LINE_LIMIT,
            )
            async for event in self.events(prompt, count_tools=turns is None):
                yield event
        finally:
            if self.process is not None:
                await asyncio.to_thread(kill_tree, self.process.pid)
                self.process = None
            shutil.rmtree(workdir, ignore_errors=True)
            shutil.rmtree(config_dir, ignore_errors=True)
            self.limiter.release()

    async def events(self, prompt: str, count_tools: bool) -> AsyncIterator[ChatEvent]:
        process = self.process
        assert process is not None and process.stdin and process.stdout and process.stderr
        process.stdin.write(prompt.encode("utf-8"))
        with contextlib.suppress(ConnectionError):
            await process.stdin.drain()
        process.stdin.close()
        tail = bytearray()

        async def collect_stderr() -> None:
            assert process.stderr
            async for chunk in process.stderr:
                tail.extend(chunk)
                del tail[:-STDERR_TAIL_BYTES]

        stderr_task = asyncio.create_task(collect_stderr())
        parser, calls, finished = StreamParser(), 0, False
        deadline = time.monotonic() + self.settings.chat_timeout_seconds
        try:
            while True:
                try:
                    line = await asyncio.wait_for(
                        process.stdout.readline(), max(deadline - time.monotonic(), 0.001)
                    )
                except TimeoutError:
                    yield ErrorEvent(code="timeout")
                    return
                if not line:
                    break
                for event in parser.feed(line.decode("utf-8", errors="replace")):
                    finished = finished or isinstance(event, Final | ErrorEvent)
                    calls += isinstance(event, ToolCall)
                    yield event
                    if count_tools and calls > self.settings.chat_max_turns:
                        yield ErrorEvent(code="max_turns")
                        return
            await process.wait()
            await stderr_task
            if self.cancelled:
                yield ErrorEvent(code="cancelled")
            elif process.returncode != 0 and not finished:
                yield ErrorEvent(code=failure_code(tail.decode("utf-8", errors="replace")))
        finally:
            stderr_task.cancel()

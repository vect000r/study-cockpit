import json
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from typing import Any

GH_TIMEOUT_SECONDS = 15.0
CACHE_SECONDS = 300.0
REPO_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}$")
AUTH_MARKERS = ("gh auth login", "not logged in", "http 401", "authentication")


class GhError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def valid_repo(name: str) -> bool:
    return REPO_PATTERN.fullmatch(name) is not None


def gh_command() -> list[str]:
    binary = shutil.which("gh")
    if binary is None:
        raise GhError("gh_missing")
    return [binary]


def run_gh(args: list[str], timeout: float = GH_TIMEOUT_SECONDS) -> Any:
    command = gh_command()
    try:
        result = subprocess.run(
            [*command, *args], capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as error:
        raise GhError("gh_timeout") from error
    except OSError as error:
        raise GhError("gh_missing") from error
    if result.returncode != 0:
        message = result.stderr.lower()
        if any(marker in message for marker in AUTH_MARKERS):
            raise GhError("gh_auth")
        raise GhError("gh_not_found" if "http 404" in message else "gh_failed")
    try:
        return json.loads(result.stdout)
    except ValueError as error:
        raise GhError("gh_failed") from error


class TtlCache:
    def __init__(
        self, ttl: float = CACHE_SECONDS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.ttl, self.clock = ttl, clock
        self.items: dict[str, tuple[float, Any]] = {}

    def get_or_load(self, key: str, load: Callable[[], Any]) -> Any:
        found = self.items.get(key)
        if found is not None and self.clock() - found[0] < self.ttl:
            return found[1]
        value = load()
        self.items[key] = (self.clock(), value)
        return value

    def clear(self) -> None:
        self.items.clear()

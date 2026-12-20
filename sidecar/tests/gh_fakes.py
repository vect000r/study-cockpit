import json
import os
import stat
import sys
from pathlib import Path

import pytest

from cockpit.integrations.github import gh

WINDOWS = sys.platform == "win32"
FAKE = Path(__file__).parent / "fixtures" / "fake_gh.py"


def install_fake_gh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str = "ok") -> Path:
    directory = tmp_path / "bin"
    directory.mkdir(exist_ok=True)
    if WINDOWS:
        monkeypatch.setattr(gh, "gh_command", lambda: [sys.executable, str(FAKE)])
    else:
        script = directory / "gh"
        script.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n')
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    log = tmp_path / "gh.log"
    system = os.environ.get("SYSTEMROOT", "") + r"\System32"
    monkeypatch.setenv("PATH", f"{directory}{os.pathsep}{system}" if WINDOWS else str(directory))
    monkeypatch.setenv("FAKE_GH_MODE", mode)
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    return log


def recorded(log: Path) -> list[list[str]]:
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

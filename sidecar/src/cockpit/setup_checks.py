import os
import shutil
import subprocess
from pathlib import Path

import httpx
from pydantic import BaseModel

COMMAND_TIMEOUT = 5.0
ANKI_TIMEOUT = 2.0
ANKI_URL = "http://127.0.0.1:8765"
DOCLING_MODELS_DIR = "docling/models"
CLAUDE_PLAN_NOTE = "Uses your own Claude plan limits"
CLAUDE_HINT = "Install Claude Code, run `claude` once and sign in"
ANKI_HINT = "Open Anki with the AnkiConnect add-on"
GH_HINT = "Install GitHub CLI and run `gh auth login`"
VAULT_HINT = "Pick a vault folder in Settings"
MODELS_HINT = "Models will download on first import"


class CheckResult(BaseModel):
    id: str
    ok: bool
    detail: str
    hint: str | None = None
    info: str | None = None


def passed(check_id: str, detail: str, info: str | None = None) -> CheckResult:
    return CheckResult(id=check_id, ok=True, detail=detail, info=info)


def failed(check_id: str, detail: str, hint: str) -> CheckResult:
    return CheckResult(id=check_id, ok=False, detail=detail, hint=hint)


def run_quietly(command: list[str], timeout: float) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def check_vault(vault: Path | None) -> CheckResult:
    if vault is None:
        return failed("vault", "No vault selected", VAULT_HINT)
    if not vault.is_dir() or not os.access(vault, os.R_OK):
        return failed("vault", "The vault folder is not readable", VAULT_HINT)
    return passed("vault", "Vault is readable")


def check_claude(timeout: float = COMMAND_TIMEOUT) -> CheckResult:
    binary = shutil.which("claude")
    if binary is None:
        return failed("claude", "claude was not found on PATH", CLAUDE_HINT)
    result = run_quietly([binary, "--version"], timeout)
    if result is None or result.returncode != 0:
        return failed("claude", "claude did not answer --version", CLAUDE_HINT)
    version = result.stdout.strip().splitlines()[0] if result.stdout.strip() else "claude"
    return passed("claude", version, CLAUDE_PLAN_NOTE)


def check_anki(timeout: float = ANKI_TIMEOUT, url: str = ANKI_URL) -> CheckResult:
    try:
        response = httpx.post(url, json={"action": "version", "version": 6}, timeout=timeout)
        version = response.json().get("result")
    except (httpx.HTTPError, ValueError, AttributeError):
        return failed("anki", "AnkiConnect did not answer", ANKI_HINT)
    if response.status_code != 200 or not isinstance(version, int):
        return failed("anki", "AnkiConnect did not answer", ANKI_HINT)
    return passed("anki", f"AnkiConnect version {version}")


def check_gh(timeout: float = COMMAND_TIMEOUT) -> CheckResult:
    binary = shutil.which("gh")
    if binary is None:
        return failed("gh", "gh was not found on PATH", GH_HINT)
    version = run_quietly([binary, "--version"], timeout)
    if version is None or version.returncode != 0:
        return failed("gh", "gh did not answer --version", GH_HINT)
    auth = run_quietly([binary, "auth", "status"], timeout)
    if auth is None or auth.returncode != 0:
        return failed("gh", "gh is not signed in", GH_HINT)
    return passed("gh", "gh is installed and signed in")


def huggingface_hub_dir() -> Path:
    explicit = os.environ.get("HF_HUB_CACHE")
    if explicit:
        return Path(explicit)
    home = os.environ.get("HF_HOME")
    base = Path(home) if home else Path.home() / ".cache" / "huggingface"
    return base / "hub"


def docling_models_dir() -> Path:
    explicit = os.environ.get("DOCLING_ARTIFACTS_PATH")
    return Path(explicit) if explicit else Path.home() / ".cache" / DOCLING_MODELS_DIR


def has_files(directory: Path) -> bool:
    return directory.is_dir() and any(directory.iterdir())


def embedding_cached(model: str, hub_dir: Path) -> bool:
    return has_files(hub_dir / f"models--{model.replace('/', '--')}" / "snapshots")


def check_models(
    embedding_model: str, hub_dir: Path | None = None, docling_dir: Path | None = None
) -> CheckResult:
    embedding = embedding_cached(embedding_model, hub_dir or huggingface_hub_dir())
    docling = has_files(docling_dir or docling_models_dir())
    missing = [
        name
        for name, present in (("embedding model", embedding), ("Docling models", docling))
        if not present
    ]
    if missing:
        return failed("models", f"Not downloaded yet: {', '.join(missing)}", MODELS_HINT)
    return passed("models", "Embedding and Docling models are cached")

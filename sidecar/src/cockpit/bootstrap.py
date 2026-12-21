import os
import sys
from pathlib import Path

from pydantic import BaseModel

from cockpit import setup_checks
from cockpit.config.store import Config


class EnvironmentState(BaseModel):
    python: str
    prefix: str
    mcp_command: str | None
    models_ready: bool
    models_detail: str


def scripts_dir(prefix: Path) -> Path:
    return prefix / ("Scripts" if os.name == "nt" else "bin")


def mcp_command(prefix: Path) -> Path | None:
    name = "cockpit-mcp.exe" if os.name == "nt" else "cockpit-mcp"
    candidate = scripts_dir(prefix) / name
    return candidate if candidate.is_file() else None


def environment_state(
    prefix: Path | None = None, embedding_model: str | None = None
) -> EnvironmentState:
    root = prefix or Path(sys.prefix)
    mcp = mcp_command(root)
    models = setup_checks.check_models(embedding_model or Config().embedding_model)
    return EnvironmentState(
        python=sys.version.split()[0],
        prefix=str(root),
        mcp_command=str(mcp) if mcp else None,
        models_ready=models.ok,
        models_detail=models.detail,
    )

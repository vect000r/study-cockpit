import json
import os
import sys

from typer.testing import CliRunner

from cockpit.bootstrap import environment_state, mcp_command
from cockpit.cli import app

MCP_NAME = "cockpit-mcp.exe" if os.name == "nt" else "cockpit-mcp"
SCRIPTS = "Scripts" if os.name == "nt" else "bin"


def test_reports_the_mcp_command_inside_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setenv("DOCLING_ARTIFACTS_PATH", str(tmp_path / "docling"))
    scripts = tmp_path / "venv" / SCRIPTS
    scripts.mkdir(parents=True)
    (scripts / MCP_NAME).write_text("")
    state = environment_state(tmp_path / "venv", "org/model")
    assert state.mcp_command == str(scripts / MCP_NAME)
    assert state.prefix == str(tmp_path / "venv")
    assert state.python == sys.version.split()[0]


def test_reports_missing_mcp_command_and_models(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setenv("DOCLING_ARTIFACTS_PATH", str(tmp_path / "docling"))
    state = environment_state(tmp_path, "org/model")
    assert mcp_command(tmp_path) is None
    assert state.mcp_command is None
    assert state.models_ready is False
    assert "Not downloaded yet" in state.models_detail


def test_reports_cached_models(tmp_path, monkeypatch):
    snapshots = tmp_path / "hf" / "hub" / "models--org--model" / "snapshots" / "rev"
    snapshots.mkdir(parents=True)
    (snapshots / "weights").write_text("x")
    docling = tmp_path / "docling"
    docling.mkdir()
    (docling / "layout").write_text("x")
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setenv("DOCLING_ARTIFACTS_PATH", str(docling))
    state = environment_state(tmp_path, "org/model")
    assert state.models_ready is True


def test_the_bootstrap_command_prints_json():
    result = CliRunner().invoke(app, ["bootstrap"])
    assert result.exit_code == 0
    assert set(json.loads(result.stdout)) == {
        "python",
        "prefix",
        "mcp_command",
        "models_ready",
        "models_detail",
    }

import json
import secrets
import socket
import sys
import threading
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from cockpit.api.app import create_app
from cockpit.bootstrap import environment_state
from cockpit.eval import cli as eval_cli
from cockpit.eval.runner import EvalOptions
from cockpit.index.embedder import DEFAULT_MODEL
from cockpit.settings import Settings

app = typer.Typer(add_completion=False, no_args_is_help=True)
TOKEN_BYTES = 32


def listening_socket(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((host, port))
    sock.listen()
    return sock


def stop_when_stdin_closes(server: uvicorn.Server) -> None:
    def wait() -> None:
        sys.stdin.buffer.read()
        server.should_exit = True

    threading.Thread(target=wait, daemon=True).start()


@app.callback()
def main() -> None:
    return None


@app.command()
def bootstrap() -> None:
    print(environment_state().model_dump_json())


@app.command()
def serve(port: Annotated[int, typer.Option(min=0, max=65535)] = 0) -> None:
    settings = Settings()
    token = secrets.token_urlsafe(TOKEN_BYTES)
    sock = listening_socket(settings.host, port)
    bound_port = sock.getsockname()[1]
    application = create_app(token, bound_port)
    config = uvicorn.Config(
        application,
        log_level=settings.log_level,
        access_log=False,
        # Open event streams never finish on their own; do not wait for them on exit.
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    stop_when_stdin_closes(server)
    print(json.dumps({"event": "ready", "port": bound_port, "token": token}), flush=True)
    application.state.index.start_watching()
    try:
        server.run(sockets=[sock])
    finally:
        application.state.index.stop_watching()


@app.command("eval")
def evaluate(
    golden: Annotated[Path, typer.Option()] = eval_cli.DEFAULT_GOLDEN,
    vault: Annotated[Path | None, typer.Option()] = None,
    embedder: Annotated[str, typer.Option()] = "hash",
    model: Annotated[str, typer.Option()] = DEFAULT_MODEL,
    backend: Annotated[str, typer.Option()] = "mock",
    judge: Annotated[bool, typer.Option("--judge")] = False,
    acse: Annotated[bool, typer.Option("--acse")] = False,
    samples: Annotated[int, typer.Option("--samples")] = 10,
    k: Annotated[str, typer.Option("--k")] = "1,3,5,8",
    limit: Annotated[int | None, typer.Option()] = None,
    out: Annotated[Path | None, typer.Option()] = None,
    baseline: Annotated[Path | None, typer.Option()] = None,
    update_baseline: Annotated[bool, typer.Option("--update-baseline")] = False,
    yes: Annotated[bool, typer.Option("--yes")] = False,
) -> None:
    try:
        ks = eval_cli.parse_ks(k)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from None
    options = EvalOptions(
        golden=golden,
        vault=vault,
        embedder=embedder,
        model=model,
        backend=backend,
        judge=judge,
        acse=acse,
        samples=samples,
        ks=ks,
        limit=limit,
    )
    raise typer.Exit(eval_cli.execute(options, out, baseline, update_baseline, yes, typer.echo))

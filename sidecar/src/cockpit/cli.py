import json
import secrets
import socket
import sys
import threading
from typing import Annotated

import typer
import uvicorn

from cockpit.api.app import create_app
from cockpit.bootstrap import environment_state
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

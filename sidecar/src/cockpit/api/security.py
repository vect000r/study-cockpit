import secrets

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

OPEN_ROUTE = ("GET", "/health")
BEARER_PREFIX = "Bearer "
ALLOWED_ORIGINS = ["tauri://localhost", "http://tauri.localhost", "http://127.0.0.1:1420"]


def allowed_hosts(port: int) -> frozenset[str]:
    return frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})


def is_authorized(header: str | None, token: str) -> bool:
    if header is None or not header.startswith(BEARER_PREFIX):
        return False
    presented = header[len(BEARER_PREFIX) :].encode()
    return secrets.compare_digest(presented, token.encode())


def header_of(scope: Scope, name: bytes) -> str | None:
    for key, value in scope["headers"]:
        if key == name:
            return value.decode("latin-1")
    return None


class HostGuard:
    def __init__(self, app: ASGIApp, hosts: frozenset[str]) -> None:
        self.app = app
        self.hosts = hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and header_of(scope, b"host") not in self.hosts:
            response = JSONResponse({"detail": "Bad host"}, status_code=400)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


class TokenGuard:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self.token = token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and not self._open(scope)
            and not is_authorized(header_of(scope, b"authorization"), self.token)
        ):
            response = JSONResponse(
                {"detail": "Unauthorized"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _open(scope: Scope) -> bool:
        return (scope["method"], scope["path"]) == OPEN_ROUTE

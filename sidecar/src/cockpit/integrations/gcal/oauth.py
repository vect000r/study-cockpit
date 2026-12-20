import asyncio
import base64
import hashlib
import secrets as randomness
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from cockpit.integrations.gcal.tokens import (
    SCOPES,
    TOKEN_URL,
    GoogleError,
    GoogleTokens,
    http_client,
    token_error,
)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
CALLBACK_TIMEOUT = 300.0
PAGE = b"<html><body><p>You can close this tab and return to Study Cockpit.</p></body></html>"
CALLBACK_ERRORS = {"access_denied": "access_denied", "unauthorized_client": "client_user_mismatch"}


def pkce_pair() -> tuple[str, str]:
    verifier = randomness.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def new_state() -> str:
    return randomness.token_urlsafe(32)


def auth_url(client_id: str, redirect: str, challenge: str, state: str) -> str:
    query = {
        "client_id": client_id,
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{AUTH_URL}?{urlencode(query)}"


class LoopbackListener:
    def __init__(self, state: str) -> None:
        self.state = state
        self.path = f"/{randomness.token_urlsafe(16)}"
        self.outcome: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self.server: asyncio.Server | None = None

    async def start(self) -> str:
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}{self.path}"

    async def respond(self, writer: asyncio.StreamWriter, status: str, body: bytes) -> None:
        head = f"HTTP/1.1 {status}\r\nContent-Type: text/html\r\nContent-Length: {len(body)}\r\n"
        writer.write(head.encode("ascii") + b"Connection: close\r\n\r\n" + body)
        await writer.drain()
        writer.close()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), 5.0)
            parts = line.decode("latin-1").split(" ")
            target = urlsplit(parts[1]) if len(parts) > 1 else urlsplit("")
            params = parse_qs(target.query)
            if parts[0] != "GET" or target.path != self.path:
                await self.respond(writer, "404 Not Found", b"")
                return
            if params.get("state", [""])[0] != self.state:
                await self.respond(writer, "400 Bad Request", b"")
                return
            await self.respond(writer, "200 OK", PAGE)
            self.finish(params)
        except (TimeoutError, ConnectionError, UnicodeDecodeError):
            writer.close()

    def finish(self, params: dict[str, list[str]]) -> None:
        if self.outcome.done():
            return
        if "error" in params:
            code = CALLBACK_ERRORS.get(params["error"][0], "access_denied")
            self.outcome.set_exception(GoogleError(code))
        elif "code" in params:
            self.outcome.set_result(params["code"][0])

    async def wait(self, timeout: float = CALLBACK_TIMEOUT) -> str:
        try:
            return await asyncio.wait_for(asyncio.shield(self.outcome), timeout)
        except TimeoutError:
            raise GoogleError("timeout") from None
        finally:
            await self.close()

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None


async def exchange_code(client: tuple[str, str], code: str, verifier: str, redirect: str) -> dict:
    payload = {
        "client_id": client[0],
        "client_secret": client[1],
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    }
    try:
        async with http_client() as http:
            response = await http.post(TOKEN_URL, data=payload)
    except httpx.HTTPError:
        raise GoogleError("network") from None
    if response.status_code != 200:
        raise token_error(response)
    return response.json()


async def authorize(
    tokens: GoogleTokens, listener: LoopbackListener, verifier: str, redirect: str
) -> None:
    client = tokens.client()
    if client is None:
        await listener.close()
        raise GoogleError("no_client")
    code = await listener.wait()
    body = await exchange_code(client, code, verifier, redirect)
    tokens.remember_access(body)
    tokens.store_grant(body.get("refresh_token"), body.get("scope", ""))

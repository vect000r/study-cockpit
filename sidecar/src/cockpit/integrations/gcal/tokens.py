import contextlib
import re
import time
from collections.abc import Callable

import httpx

from cockpit import secrets

TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
CLIENT_ID = "google_client_id"
CLIENT_SECRET = "google_client_secret"
REFRESH_TOKEN = "google_refresh_token"
GRANTED_SCOPES = "google_scopes"
WRITE_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
READ_SCOPES = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly",
)
SCOPES = (WRITE_SCOPE, *READ_SCOPES)
EXPIRY_MARGIN = 60
CLIENT_ID_PATTERN = re.compile(r"\d+-[\w-]+\.apps\.googleusercontent\.com")


class GoogleError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10.0)


def valid_client_id(value: str) -> bool:
    return CLIENT_ID_PATTERN.fullmatch(value) is not None


def token_error(response: httpx.Response) -> GoogleError:
    try:
        error = response.json().get("error")
    except ValueError:
        error = None
    if error == "invalid_client":
        return GoogleError("invalid_client")
    if error == "unauthorized_client":
        return GoogleError("client_user_mismatch")
    if error == "invalid_grant":
        return GoogleError("reauthorize")
    if error == "access_denied":
        return GoogleError("access_denied")
    return GoogleError("token_failed")


class GoogleTokens:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.access: str | None = None
        self.expires_at = 0.0

    def client(self) -> tuple[str, str] | None:
        client_id = secrets.get(CLIENT_ID)
        client_secret = secrets.get(CLIENT_SECRET)
        if client_id and client_secret:
            return client_id, client_secret
        return None

    def set_client(self, client_id: str, client_secret: str) -> None:
        secrets.set(CLIENT_ID, client_id)
        secrets.set(CLIENT_SECRET, client_secret)

    def store_grant(self, refresh_token: str | None, scope: str) -> None:
        if refresh_token:
            secrets.set(REFRESH_TOKEN, refresh_token)
        secrets.set(GRANTED_SCOPES, scope)

    def remember_access(self, body: dict) -> None:
        self.access = body.get("access_token")
        self.expires_at = self.clock() + float(body.get("expires_in", 0)) - EXPIRY_MARGIN

    def connected(self) -> bool:
        return bool(secrets.get(REFRESH_TOKEN))

    def scopes(self) -> set[str]:
        return set((secrets.get(GRANTED_SCOPES) or "").split())

    def can_write(self) -> bool:
        return self.connected() and WRITE_SCOPE in self.scopes()

    def can_read(self) -> bool:
        return self.connected() and all(scope in self.scopes() for scope in READ_SCOPES)

    async def access_token(self) -> str:
        if self.access and self.clock() < self.expires_at:
            return self.access
        client = self.client()
        refresh = secrets.get(REFRESH_TOKEN)
        if not client or not refresh:
            raise GoogleError("not_connected")
        payload = {
            "client_id": client[0],
            "client_secret": client[1],
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }
        try:
            async with http_client() as http:
                response = await http.post(TOKEN_URL, data=payload)
        except httpx.HTTPError:
            raise GoogleError("network") from None
        if response.status_code != 200:
            raise token_error(response)
        self.remember_access(response.json())
        if self.access is None:
            raise GoogleError("token_failed")
        return self.access

    async def disconnect(self, forget_client: bool = False) -> None:
        refresh = secrets.get(REFRESH_TOKEN)
        if refresh:
            with contextlib.suppress(httpx.HTTPError):
                async with http_client() as http:
                    await http.post(REVOKE_URL, data={"token": refresh})
        self.access = None
        self.expires_at = 0.0
        secrets.delete(REFRESH_TOKEN)
        secrets.delete(GRANTED_SCOPES)
        if forget_client:
            secrets.delete(CLIENT_ID)
            secrets.delete(CLIENT_SECRET)

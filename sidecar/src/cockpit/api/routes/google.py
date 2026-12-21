import asyncio
import webbrowser

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, SecretStr

from cockpit import secrets
from cockpit.integrations.gcal import oauth
from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens, valid_client_id

router = APIRouter()


class GoogleFlow:
    def __init__(self) -> None:
        self.task: asyncio.Task | None = None
        self.error: str | None = None

    def running(self) -> bool:
        return self.task is not None and not self.task.done()


class ClientBody(BaseModel):
    client_id: str
    client_secret: SecretStr


class DisconnectBody(BaseModel):
    forget_client: bool = False


class GoogleStatus(BaseModel):
    client_set: bool
    connected: bool
    connecting: bool
    error: str | None
    scopes: list[str]
    can_write: bool
    can_read: bool


class ConnectResult(BaseModel):
    auth_url: str


def keychain_failure() -> HTTPException:
    return HTTPException(status_code=503, detail="keychain_unavailable")


def open_browser(url: str) -> None:
    webbrowser.open(url)


def status_of(request: Request) -> GoogleStatus:
    tokens: GoogleTokens = request.app.state.google
    flow: GoogleFlow = request.app.state.google_flow
    try:
        return GoogleStatus(
            client_set=tokens.client() is not None,
            connected=tokens.connected(),
            connecting=flow.running(),
            error=flow.error,
            scopes=sorted(tokens.scopes()),
            can_write=tokens.can_write(),
            can_read=tokens.can_read(),
        )
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None


async def run_flow(
    tokens: GoogleTokens,
    flow: GoogleFlow,
    listener: oauth.LoopbackListener,
    verifier: str,
    redirect: str,
) -> None:
    try:
        await oauth.authorize(tokens, listener, verifier, redirect)
    except GoogleError as error:
        flow.error = error.code
    except secrets.SecretsUnavailable:
        flow.error = "keychain_unavailable"


@router.get("/google/status")
def read_status(request: Request) -> GoogleStatus:
    return status_of(request)


@router.post("/google/client")
def write_client(body: ClientBody, request: Request) -> GoogleStatus:
    client_id = body.client_id.strip()
    client_secret = body.client_secret.get_secret_value().strip()
    if not valid_client_id(client_id) or not client_secret:
        raise HTTPException(status_code=422, detail="invalid_client_id")
    try:
        request.app.state.google.set_client(client_id, client_secret)
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None
    return status_of(request)


@router.post("/google/connect")
async def connect(request: Request) -> ConnectResult:
    tokens: GoogleTokens = request.app.state.google
    flow: GoogleFlow = request.app.state.google_flow
    try:
        client = tokens.client()
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None
    if client is None:
        raise HTTPException(status_code=409, detail="no_client")
    if flow.running():
        raise HTTPException(status_code=409, detail="already_connecting")
    verifier, challenge = oauth.pkce_pair()
    state = oauth.new_state()
    listener = oauth.LoopbackListener(state)
    redirect = await listener.start()
    url = oauth.auth_url(client[0], redirect, challenge, state)
    flow.error = None
    flow.task = asyncio.create_task(run_flow(tokens, flow, listener, verifier, redirect))
    try:
        open_browser(url)
    except OSError:
        flow.task.cancel()
        await listener.close()
        raise HTTPException(status_code=500, detail="browser_unavailable") from None
    return ConnectResult(auth_url=url)


@router.post("/google/disconnect")
async def disconnect(body: DisconnectBody, request: Request) -> GoogleStatus:
    try:
        await request.app.state.google.disconnect(body.forget_client)
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None
    request.app.state.google_flow.error = None
    return status_of(request)

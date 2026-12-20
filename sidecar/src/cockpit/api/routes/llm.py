import contextlib

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, SecretStr

from cockpit import secrets
from cockpit.llm.backend import ErrorEvent, Final
from cockpit.llm.claude_cli import ClaudeCliBackend
from cockpit.llm.modes import API_KEY_NAME, LlmMode, valid_key

router = APIRouter()
TEST_PROMPT = "Reply with the single word OK."


class ModeBody(BaseModel):
    mode: LlmMode


class KeyBody(BaseModel):
    key: SecretStr


class ModeState(BaseModel):
    mode: LlmMode
    key_set: bool


class TestResult(BaseModel):
    ok: bool
    code: str | None = None


def stored_key() -> str | None:
    try:
        return secrets.get(API_KEY_NAME)
    except secrets.SecretsUnavailable:
        return None


def state_of(request: Request) -> ModeState:
    config = request.app.state.store.load()
    return ModeState(mode=config.llm_mode, key_set=stored_key() is not None)


def keychain_failure() -> HTTPException:
    return HTTPException(status_code=503, detail="keychain_unavailable")


@router.get("/llm/mode")
def read_mode(request: Request) -> ModeState:
    return state_of(request)


@router.put("/llm/mode")
def write_mode(body: ModeBody, request: Request) -> ModeState:
    store = request.app.state.store
    store.save(store.load().model_copy(update={"llm_mode": body.mode}))
    return state_of(request)


@router.put("/llm/api-key")
def write_key(body: KeyBody, request: Request) -> ModeState:
    key = body.key.get_secret_value()
    if not valid_key(key):
        raise HTTPException(status_code=422, detail="invalid_key_format")
    try:
        secrets.set(API_KEY_NAME, key)
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None
    return state_of(request)


@router.delete("/llm/api-key")
def remove_key(request: Request) -> ModeState:
    try:
        secrets.delete(API_KEY_NAME)
    except secrets.SecretsUnavailable:
        raise keychain_failure() from None
    return state_of(request)


@router.post("/llm/test")
async def test_run(request: Request) -> TestResult:
    state = request.app.state
    config = state.store.load()
    backend = ClaudeCliBackend(
        state.settings,
        lambda: config.vault_path or state.settings.vault_path,
        state.limiter,
        lambda: config.llm_mode,
        stored_key,
    )
    async with contextlib.aclosing(backend.start(TEST_PROMPT, None, None)) as events:
        async for event in events:
            if isinstance(event, Final):
                return TestResult(ok=True)
            if isinstance(event, ErrorEvent):
                return TestResult(ok=False, code=event.code)
    return TestResult(ok=False, code="no_result")

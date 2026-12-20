import asyncio
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx

from cockpit.integrations.gcal import oauth
from cockpit.integrations.gcal import tokens as t
from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens

CLIENT = ("123456789012-abc.apps.googleusercontent.com", "secret")


def test_pkce_pair_matches() -> None:
    verifier, challenge = oauth.pkce_pair()
    digest = hashlib.sha256(verifier.encode()).digest()
    assert challenge == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    assert 43 <= len(verifier) <= 128
    assert oauth.pkce_pair()[0] != verifier


def test_auth_url_parameters() -> None:
    state = oauth.new_state()
    assert len(state) >= 43
    query = parse_qs(urlsplit(oauth.auth_url("cid", "http://127.0.0.1:1/x", "chal", state)).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["access_type"] == ["offline"]
    assert query["state"] == [state]
    assert query["scope"] == [" ".join(t.SCOPES)]


async def hit(url: str) -> int:
    async with httpx.AsyncClient() as http:
        return (await http.get(url)).status_code


def test_callback_delivers_code_and_closes() -> None:
    async def run() -> tuple[str, bool]:
        listener = oauth.LoopbackListener("st")
        redirect = await listener.start()
        waiter = asyncio.create_task(listener.wait())
        assert await hit(redirect.rsplit("/", 1)[0] + "/other?state=st&code=x") == 404
        assert await hit(f"{redirect}?state=wrong&code=bad") == 400
        assert await hit(f"{redirect}?state=st&code=good") == 200
        code = await waiter
        with pytest.raises(httpx.HTTPError):
            await hit(f"{redirect}?state=st&code=again")
        return code, listener.server is None

    assert asyncio.run(run()) == ("good", True)


def test_timeout() -> None:
    async def run() -> None:
        listener = oauth.LoopbackListener("st")
        await listener.start()
        await listener.wait(0.05)

    with pytest.raises(GoogleError) as caught:
        asyncio.run(run())
    assert caught.value.code == "timeout"


@pytest.mark.parametrize(
    ("error", "code"),
    [("access_denied", "access_denied"), ("unauthorized_client", "client_user_mismatch")],
)
def test_callback_errors_are_mapped(error: str, code: str) -> None:
    async def run() -> None:
        listener = oauth.LoopbackListener("st")
        redirect = await listener.start()
        waiter = asyncio.create_task(listener.wait())
        await hit(f"{redirect}?state=st&error={error}")
        await waiter

    with pytest.raises(GoogleError) as caught:
        asyncio.run(run())
    assert caught.value.code == code


@pytest.mark.usefixtures("memory_keyring")
@respx.mock
def test_authorize_stores_grant() -> None:
    respx.route(host="127.0.0.1").pass_through()
    route = respx.post(t.TOKEN_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "access_token": "a",
                "expires_in": 3600,
                "refresh_token": "r",
                "scope": t.WRITE_SCOPE,
            },
        )
    )
    tokens = GoogleTokens()
    tokens.set_client(*CLIENT)

    async def run() -> None:
        listener = oauth.LoopbackListener("st")
        redirect = await listener.start()
        task = asyncio.create_task(oauth.authorize(tokens, listener, "ver", redirect))
        await hit(f"{redirect}?state=st&code=c1")
        await task

    asyncio.run(run())
    body = parse_qs(route.calls[0].request.content.decode())
    assert body["code_verifier"] == ["ver"]
    assert body["code"] == ["c1"]
    assert tokens.can_write() and not tokens.can_read()


@respx.mock
def test_exchange_failure_is_mapped() -> None:
    respx.post(t.TOKEN_URL).mock(return_value=httpx.Response(400, json={"error": "invalid_client"}))
    with pytest.raises(GoogleError) as caught:
        asyncio.run(oauth.exchange_code(CLIENT, "c", "v", "http://127.0.0.1:1/x"))
    assert caught.value.code == "invalid_client"

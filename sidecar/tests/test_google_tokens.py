import asyncio
import logging

import httpx
import pytest
import respx

from cockpit import secrets
from cockpit.integrations.gcal import tokens as t
from cockpit.integrations.gcal.tokens import GoogleError, GoogleTokens, valid_client_id

CLIENT_ID = "123456789012-abcdefghijklmnop.apps.googleusercontent.com"
SCOPE = " ".join(t.SCOPES)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def tokens(memory_keyring):
    assert memory_keyring is not None
    store = GoogleTokens(Clock())
    store.set_client(CLIENT_ID, "shh-client-secret")
    store.store_grant("refresh-1", SCOPE)
    return store


def test_client_id_format() -> None:
    assert valid_client_id(CLIENT_ID)
    assert not valid_client_id("abc.apps.googleusercontent.com")
    assert not valid_client_id("123456789012-abcdefghijklmnop.example.com")


@respx.mock
def test_refresh_on_expiry(tokens: GoogleTokens) -> None:
    route = respx.post(t.TOKEN_URL).mock(
        side_effect=[
            httpx.Response(200, json={"access_token": "a1", "expires_in": 3600}),
            httpx.Response(200, json={"access_token": "a2", "expires_in": 3600}),
        ]
    )
    assert asyncio.run(tokens.access_token()) == "a1"
    assert asyncio.run(tokens.access_token()) == "a1"
    assert route.call_count == 1
    tokens.clock.now += 4000
    assert asyncio.run(tokens.access_token()) == "a2"
    assert route.call_count == 2


@respx.mock
def test_refresh_errors_are_mapped(tokens: GoogleTokens) -> None:
    respx.post(t.TOKEN_URL).mock(
        return_value=httpx.Response(401, json={"error": "invalid_client", "secret": "leak"})
    )
    with pytest.raises(GoogleError) as caught:
        asyncio.run(tokens.access_token())
    assert caught.value.code == "invalid_client"
    assert "leak" not in str(caught.value)


@pytest.mark.usefixtures("memory_keyring")
def test_partial_grant_sets_capabilities() -> None:
    store = GoogleTokens()
    assert not store.can_write() and not store.can_read()
    store.store_grant("r", t.WRITE_SCOPE)
    assert store.can_write() and not store.can_read()
    store.store_grant(None, " ".join(t.READ_SCOPES))
    assert store.can_read() and not store.can_write()


@respx.mock
def test_disconnect_revokes_and_forgets(tokens: GoogleTokens) -> None:
    revoke = respx.post(t.REVOKE_URL).mock(return_value=httpx.Response(200))
    asyncio.run(tokens.disconnect())
    assert revoke.called
    assert not tokens.connected()
    assert tokens.client() is not None
    asyncio.run(tokens.disconnect(forget_client=True))
    assert tokens.client() is None


@respx.mock
def test_disconnect_survives_revoke_failure(tokens: GoogleTokens) -> None:
    respx.post(t.REVOKE_URL).mock(side_effect=httpx.ConnectError("down"))
    asyncio.run(tokens.disconnect())
    assert secrets.get(t.REFRESH_TOKEN) is None


@respx.mock
def test_secrets_never_logged(tokens: GoogleTokens, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    respx.post(t.TOKEN_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "a1", "expires_in": 3600})
    )
    asyncio.run(tokens.access_token())
    text = caplog.text
    assert "refresh-1" not in text and "shh-client-secret" not in text and "a1" not in text

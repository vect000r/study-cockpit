import logging
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.integrations.gcal import tokens as t
from cockpit.settings import Settings
from conftest import PORT, TOKEN

CLIENT_ID = "123456789012-abcdefghijklmnop.apps.googleusercontent.com"
SECRET = "shh-client-secret"


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []
    monkeypatch.setattr("cockpit.api.routes.google.open_browser", urls.append)
    return urls


@pytest.fixture
def client(tmp_path, memory_keyring, opened):
    assert memory_keyring is not None and opened is not None
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data"))
    with TestClient(app, base_url=f"http://127.0.0.1:{PORT}") as test_client:
        yield test_client


def save_client(client: TestClient, auth: dict[str, str]) -> httpx.Response:
    body = {"client_id": CLIENT_ID, "client_secret": SECRET}
    return client.post("/google/client", json=body, headers=auth)


def test_client_id_must_have_google_format(client: TestClient, auth: dict[str, str]) -> None:
    bad = client.post(
        "/google/client", json={"client_id": "nope", "client_secret": "s"}, headers=auth
    )
    assert bad.status_code == 422
    assert save_client(client, auth).json()["client_set"] is True


def test_connect_needs_a_client(client: TestClient, auth: dict[str, str]) -> None:
    assert client.post("/google/connect", headers=auth).status_code == 409


@respx.mock
def test_connect_flow_and_no_secret_leaks(
    client: TestClient, auth: dict[str, str], opened: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    respx.route(host="127.0.0.1").pass_through()
    respx.post(t.TOKEN_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "access_token": "acc-1",
                "expires_in": 3600,
                "refresh_token": "ref-1",
                "scope": " ".join(t.SCOPES),
            },
        )
    )
    responses = [save_client(client, auth)]
    started = client.post("/google/connect", headers=auth)
    responses.append(started)
    assert opened == [started.json()["auth_url"]]
    query = parse_qs(urlsplit(opened[0]).query)
    callback = f"{query['redirect_uri'][0]}?state={query['state'][0]}&code=c1"
    assert httpx.get(callback).status_code == 200
    for _ in range(50):
        status = client.get("/google/status", headers=auth)
        if status.json()["connected"]:
            break
        time.sleep(0.05)
    responses.append(status)
    assert status.json()["can_write"] and status.json()["can_read"]
    for response in responses:
        assert SECRET not in response.text.replace(started.json()["auth_url"], "")
        assert "ref-1" not in response.text
    assert SECRET not in caplog.text and "ref-1" not in caplog.text and "acc-1" not in caplog.text


@respx.mock
def test_denied_consent_is_reported(
    client: TestClient, auth: dict[str, str], opened: list[str]
) -> None:
    respx.route(host="127.0.0.1").pass_through()
    save_client(client, auth)
    client.post("/google/connect", headers=auth)
    query = parse_qs(urlsplit(opened[0]).query)
    httpx.get(f"{query['redirect_uri'][0]}?state={query['state'][0]}&error=access_denied")
    for _ in range(50):
        status = client.get("/google/status", headers=auth).json()
        if status["error"]:
            break
        time.sleep(0.05)
    assert status["error"] == "access_denied"
    assert status["connected"] is False


@respx.mock
def test_disconnect_and_forget_client(client: TestClient, auth: dict[str, str]) -> None:
    respx.post(t.REVOKE_URL).mock(return_value=httpx.Response(200))
    save_client(client, auth)
    client.app.state.google.store_grant("r", t.WRITE_SCOPE)
    assert client.get("/google/status", headers=auth).json()["can_write"] is True
    after = client.post("/google/disconnect", json={}, headers=auth).json()
    assert after["connected"] is False and after["client_set"] is True
    forgotten = client.post("/google/disconnect", json={"forget_client": True}, headers=auth)
    assert forgotten.json()["client_set"] is False

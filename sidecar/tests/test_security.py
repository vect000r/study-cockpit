from fastapi import HTTPException
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from cockpit import __version__
from cockpit.api import security
from cockpit.api.app import create_app
from conftest import PORT, TOKEN


def test_health_needs_no_token(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_other_routes_refuse_a_missing_token(client):
    response = client.get("/anything")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_other_routes_refuse_a_wrong_token(client):
    response = client.get("/anything", headers={"Authorization": "Bearer nope"})

    assert response.status_code == 401


def test_other_routes_refuse_a_token_without_the_bearer_word(client):
    assert client.get("/anything", headers={"Authorization": TOKEN}).status_code == 401


def test_the_right_token_gets_past_the_guard(client, auth):
    assert client.get("/anything", headers=auth).status_code == 404


def test_health_only_skips_the_token_for_get(client):
    assert client.post("/health").status_code == 401


def test_tokens_are_compared_in_constant_time(client, auth, monkeypatch):
    seen = []
    real = security.secrets.compare_digest

    def spy(left, right):
        seen.append((left, right))
        return real(left, right)

    monkeypatch.setattr(security.secrets, "compare_digest", spy)

    client.get("/anything", headers=auth)

    assert seen == [(TOKEN.encode(), TOKEN.encode())]


@given(st.text(max_size=80))
def test_no_other_text_is_accepted_as_the_token(text):
    assert security.is_authorized(f"Bearer {text}", TOKEN) == (text == TOKEN)


def test_a_wrong_host_is_rejected(client, auth):
    response = client.get("/health", headers={**auth, "Host": "evil.example"})

    assert response.status_code == 400


def test_a_wrong_port_in_the_host_is_rejected(client, auth):
    response = client.get("/health", headers={**auth, "Host": f"127.0.0.1:{PORT + 1}"})

    assert response.status_code == 400


def test_localhost_with_the_right_port_is_accepted(client, auth):
    response = client.get("/health", headers={**auth, "Host": f"localhost:{PORT}"})

    assert response.status_code == 200


def test_cors_allows_the_tauri_origins(client):
    for origin in ("tauri://localhost", "http://tauri.localhost"):
        response = client.get("/health", headers={"Origin": origin})

        assert response.headers["access-control-allow-origin"] == origin


def test_cors_ignores_other_origins(client):
    response = client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


def test_errors_never_show_exception_text():
    app = create_app(TOKEN, PORT)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret detail")

    @app.get("/refuse")
    def refuse():
        raise HTTPException(status_code=409, detail="conflict")

    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)
    auth = {"Authorization": f"Bearer {TOKEN}"}

    response = client.get("/boom", headers=auth)

    assert response.status_code == 500
    assert "secret detail" not in response.text
    assert client.get("/refuse", headers=auth).status_code == 409


def test_invalid_input_never_echoes_the_value():
    app = create_app(TOKEN, PORT)

    @app.get("/number/{value}")
    def number(value: int):
        return value

    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")

    response = client.get("/number/abc-secret", headers={"Authorization": f"Bearer {TOKEN}"})

    assert response.status_code == 422
    assert "abc-secret" not in response.text

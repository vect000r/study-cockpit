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
    assert client.get("/anything", headers={"Authorization": "Bearer x"}).status_code == 401


def test_the_right_token_gets_past_the_guard(client, auth):
    assert client.get("/anything", headers=auth).status_code == 404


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


def test_only_the_local_hosts_with_the_right_port_are_accepted(client, auth):
    for host, status in [
        ("evil.example", 400),
        (f"127.0.0.1:{PORT + 1}", 400),
        (f"localhost:{PORT}", 200),
    ]:
        assert client.get("/health", headers={**auth, "Host": host}).status_code == status


def test_cors_allows_the_tauri_origins(client):
    for origin in ("tauri://localhost", "http://tauri.localhost", "http://127.0.0.1:1420"):
        response = client.get("/health", headers={"Origin": origin})

        assert response.headers["access-control-allow-origin"] == origin
    other = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_errors_never_show_exception_text():
    app = create_app(TOKEN, PORT)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret detail")

    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)
    auth = {"Authorization": f"Bearer {TOKEN}"}

    response = client.get("/boom", headers=auth)

    assert response.status_code == 500
    assert "secret detail" not in response.text

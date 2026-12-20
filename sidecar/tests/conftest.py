import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.index.embedder import HashEmbedder

PORT = 48765
TOKEN = "test-token-0123456789"


@pytest.fixture
def client() -> TestClient:
    app = create_app(TOKEN, PORT)
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture(autouse=True)
def offline_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("cockpit.api.app.QwenEmbedder", lambda _m, dim, _b, _c: HashEmbedder(dim))
    monkeypatch.setattr("cockpit.api.app.make_hybrid_chunker", lambda *_args: None)

import keyring
import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.index.embedder import HashEmbedder
from cockpit.settings import Settings
from llm_fixtures import MemoryKeyring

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


@pytest.fixture
def memory_keyring():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def llm_client(tmp_path, memory_keyring) -> TestClient:
    app = create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data"))
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)

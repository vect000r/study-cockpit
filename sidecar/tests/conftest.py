import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app

PORT = 48765
TOKEN = "test-token-0123456789"


@pytest.fixture
def client() -> TestClient:
    app = create_app(TOKEN, PORT)
    return TestClient(app, base_url=f"http://127.0.0.1:{PORT}", raise_server_exceptions=False)


@pytest.fixture
def auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}

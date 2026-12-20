from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cockpit.api.app import create_app
from cockpit.settings import Settings
from conftest import PORT, TOKEN
from vault_files import add_source


@pytest.fixture
def api(tmp_path: Path, auth: dict[str, str]) -> TestClient:
    vault = tmp_path / "vault"
    vault.mkdir()
    client = TestClient(
        create_app(TOKEN, PORT, Settings(data_dir=tmp_path / "data")),
        base_url=f"http://127.0.0.1:{PORT}",
    )
    client.put("/config", headers=auth, json={"vault_path": str(vault)})
    return client


def add(tmp_path: Path, title: str = "Notes") -> str:
    doc_id = add_source(tmp_path / "vault", "Chemia", title, ["Pierwszy akapit.", "Drugi akapit."])
    return doc_id


def test_markdown_returns_the_body_without_front_matter(api, auth, tmp_path):
    doc_id = add(tmp_path)
    response = api.get(f"/sources/{doc_id}/markdown", headers=auth)
    assert response.status_code == 200
    assert response.text.startswith("Pierwszy akapit.")
    assert "doc_id" not in response.text


def test_file_streams_the_original_with_its_media_type(api, auth, tmp_path):
    doc_id = add(tmp_path)
    files = tmp_path / "vault" / "Courses" / "Chemia" / "Sources" / "_files"
    files.mkdir()
    (files / "Notes.pdf").write_bytes(b"%PDF-1.4 original")
    response = api.get(f"/sources/{doc_id}/file", headers=auth)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content == b"%PDF-1.4 original"


def test_file_with_a_disallowed_extension_is_not_served(api, auth, tmp_path):
    doc_id = add(tmp_path)
    files = tmp_path / "vault" / "Courses" / "Chemia" / "Sources" / "_files"
    files.mkdir()
    (files / "Notes.exe").write_bytes(b"MZ")
    assert api.get(f"/sources/{doc_id}/file", headers=auth).status_code == 404


def test_unknown_and_malformed_ids_are_404(api, auth, tmp_path):
    add(tmp_path)
    for doc_id in ("0" * 64, "..%2f..%2fetc", "short"):
        for suffix in ("file", "markdown"):
            assert api.get(f"/sources/{doc_id}/{suffix}", headers=auth).status_code == 404


def test_a_symlink_that_escapes_the_files_folder_is_rejected(api, auth, tmp_path):
    doc_id = add(tmp_path)
    secret = tmp_path / "secret.pdf"
    secret.write_bytes(b"secret")
    files = tmp_path / "vault" / "Courses" / "Chemia" / "Sources" / "_files"
    files.mkdir()
    try:
        (files / "Notes.pdf").symlink_to(secret)
    except OSError:
        pytest.skip("symlinks unavailable")
    assert api.get(f"/sources/{doc_id}/file", headers=auth).status_code == 404


def test_requests_without_the_token_are_rejected(api, tmp_path):
    doc_id = add(tmp_path)
    assert api.get(f"/sources/{doc_id}/file").status_code == 401


def test_missing_markdown_file_is_404(api, auth, tmp_path):
    doc_id = add(tmp_path)
    (tmp_path / "vault" / "Courses" / "Chemia" / "Sources" / "Notes.md").unlink()
    assert api.get(f"/sources/{doc_id}/markdown", headers=auth).status_code == 404

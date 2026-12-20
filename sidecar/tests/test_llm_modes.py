import logging

from cockpit import secrets
from cockpit.llm.modes import valid_key
from llm_fixtures import KEY


def test_key_format_check():
    assert valid_key(KEY)
    assert not valid_key("sk-ant-short")
    assert not valid_key("sk-other-" + "a" * 40)
    assert not valid_key(KEY + " ")


def test_mode_defaults_to_plan_and_switches(llm_client, auth):
    assert llm_client.get("/llm/mode", headers=auth).json() == {"mode": "plan", "key_set": False}
    response = llm_client.put("/llm/mode", headers=auth, json={"mode": "api_key"})
    assert response.json() == {"mode": "api_key", "key_set": False}
    assert llm_client.get("/config", headers=auth).json()["llm_mode"] == "api_key"
    assert llm_client.put("/llm/mode", headers=auth, json={"mode": "bogus"}).status_code == 422


def test_key_is_stored_in_keychain_and_never_returned(llm_client, auth, memory_keyring, caplog):
    caplog.set_level(logging.DEBUG)
    response = llm_client.put("/llm/api-key", headers=auth, json={"key": KEY})
    assert response.json() == {"mode": "plan", "key_set": True}
    assert memory_keyring.items == {("study-cockpit", "anthropic_api_key"): KEY}
    for path in ("/llm/mode", "/config"):
        assert KEY not in llm_client.get(path, headers=auth).text
    assert KEY not in caplog.text
    removed = llm_client.delete("/llm/api-key", headers=auth)
    assert removed.json()["key_set"] is False and memory_keyring.items == {}


def test_bad_key_is_rejected_without_echo(llm_client, auth, memory_keyring):
    bad = "sk-ant-" + "x" * 5
    response = llm_client.put("/llm/api-key", headers=auth, json={"key": bad})
    assert response.status_code == 422 and bad not in response.text
    assert memory_keyring.items == {}


def test_missing_keychain_backend_gives_503(llm_client, auth, monkeypatch):
    def broken(*_args):
        raise secrets.SecretsUnavailable

    monkeypatch.setattr("cockpit.secrets.set", broken)
    response = llm_client.put("/llm/api-key", headers=auth, json={"key": KEY})
    assert response.status_code == 503 and KEY not in response.text

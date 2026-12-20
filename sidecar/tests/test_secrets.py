import keyring
import pytest
from keyring.backends.fail import Keyring as FailKeyring

from cockpit import secrets
from llm_fixtures import MemoryKeyring


def test_round_trip_uses_one_entry_per_value(memory_keyring: MemoryKeyring) -> None:
    secrets.set("a", "1")
    secrets.set("b", "2")
    assert secrets.get("a") == "1"
    assert memory_keyring.items == {("study-cockpit", "a"): "1", ("study-cockpit", "b"): "2"}
    secrets.delete("a")
    secrets.delete("a")
    assert secrets.get("a") is None


def test_missing_backend_gives_hint() -> None:
    previous = keyring.get_keyring()
    keyring.set_keyring(FailKeyring())
    try:
        with pytest.raises(secrets.SecretsUnavailable) as caught:
            secrets.set("a", "1")
    finally:
        keyring.set_keyring(previous)
    assert "Secret Service" in caught.value.hint

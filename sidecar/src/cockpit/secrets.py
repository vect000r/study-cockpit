import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE = "study-cockpit"


class SecretsUnavailable(Exception):
    pass


def get(name: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, name)
    except KeyringError as error:
        raise SecretsUnavailable from error


def set(name: str, value: str) -> None:
    try:
        keyring.set_password(SERVICE, name, value)
    except KeyringError as error:
        raise SecretsUnavailable from error


def delete(name: str) -> None:
    try:
        keyring.delete_password(SERVICE, name)
    except PasswordDeleteError:
        return
    except KeyringError as error:
        raise SecretsUnavailable from error

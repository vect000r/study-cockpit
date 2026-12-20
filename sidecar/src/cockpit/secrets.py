import keyring
from keyring.errors import KeyringError, NoKeyringError, PasswordDeleteError

SERVICE = "study-cockpit"
LINUX_HINT = "Install and unlock a Secret Service keyring such as gnome-keyring or KWallet."


class SecretsUnavailable(Exception):
    def __init__(self, hint: str = "") -> None:
        super().__init__(hint)
        self.hint = hint


def unavailable(error: KeyringError) -> SecretsUnavailable:
    return SecretsUnavailable(LINUX_HINT if isinstance(error, NoKeyringError) else "")


def get(name: str) -> str | None:
    try:
        return keyring.get_password(SERVICE, name)
    except KeyringError as error:
        raise unavailable(error) from error


def set(name: str, value: str) -> None:
    try:
        keyring.set_password(SERVICE, name, value)
    except KeyringError as error:
        raise unavailable(error) from error


def delete(name: str) -> None:
    try:
        keyring.delete_password(SERVICE, name)
    except PasswordDeleteError:
        return
    except KeyringError as error:
        raise unavailable(error) from error

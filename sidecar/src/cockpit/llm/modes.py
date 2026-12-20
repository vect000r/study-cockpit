import os
import re
from typing import Literal

LlmMode = Literal["plan", "api_key"]
API_KEY_NAME = "anthropic_api_key"
API_KEY_ENV = "ANTHROPIC_API_KEY"
KEY_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_-]{30,300}")


def valid_key(key: str) -> bool:
    return KEY_PATTERN.fullmatch(key) is not None


def child_env(key: str) -> dict[str, str]:
    return {**os.environ, API_KEY_ENV: key}

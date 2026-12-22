import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel, field_validator

from cockpit.llm.modes import LlmMode
from cockpit.vault.paths import safe_name

# Earlier versions saved this default; it is much slower and needs far more memory.
RETIRED_DEFAULTS = {"Qwen/Qwen3-Embedding-0.6B"}


class Config(BaseModel):
    vault_path: Path | None = None
    courses_dir: str = "Courses"
    embedding_model: str = "google/embeddinggemma-2"
    search_everything: bool = False
    llm_mode: LlmMode = "plan"
    study_calendar_id: str | None = None
    read_calendars: list[str] | None = None

    @field_validator("courses_dir")
    @classmethod
    def courses_dir_is_safe(cls, value: str) -> str:
        return safe_name(value)

    @field_validator("embedding_model")
    @classmethod
    def replace_retired_default(cls, value: str) -> str:
        return "google/embeddinggemma-2" if value in RETIRED_DEFAULTS else value


class ConfigStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "config.json"

    def load(self) -> Config:
        if not self.path.is_file():
            return Config()
        return Config.model_validate_json(self.path.read_text(encoding="utf-8"))

    def save(self, config: Config) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(config.model_dump(mode="json"), indent=2, ensure_ascii=False)
        handle, temp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, self.path)

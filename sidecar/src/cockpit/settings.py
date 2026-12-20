from pathlib import Path
from typing import Literal

from platformdirs import user_data_dir
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["critical", "error", "warning", "info", "debug"]
OcrEngine = Literal["easyocr", "tesseract"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COCKPIT_", frozen=True)

    data_dir: Path = Path(user_data_dir("cockpit"))
    vault_path: Path | None = None
    host: Literal["127.0.0.1"] = "127.0.0.1"
    log_level: LogLevel = "info"
    ingest_timeout_seconds: float = 300
    ingest_max_file_bytes: int = 200 * 1024 * 1024
    ingest_max_pages: int = 1500
    ocr_engine: OcrEngine = "easyocr"
    ocr_languages: list[str] = ["pl", "en"]
    embedding_dim: int = 768
    embedding_batch_size: int = 16
    chunk_max_tokens: int = 512
    pack_target_chars: int = 1200
    pack_overlap_blocks: int = 1
    watch_debounce: float = 2.0
    chat_timeout_seconds: float = 300
    chat_runs_per_hour: int = 20
    chat_max_turns: int = 12
    chat_max_budget_usd: float | None = None

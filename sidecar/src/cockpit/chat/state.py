import json
import os
import tempfile
import threading
from pathlib import Path

from cockpit.chat.models import ChatRecord


class ChatStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "chats.json"
        self.lock = threading.Lock()

    def load(self) -> dict[str, ChatRecord]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return {key: ChatRecord.model_validate(value) for key, value in raw.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def get(self, chat_id: str) -> ChatRecord | None:
        with self.lock:
            return self.load().get(chat_id)

    def put(self, chat_id: str, record: ChatRecord) -> None:
        with self.lock:
            records = self.load()
            records[chat_id] = record
            payload = json.dumps(
                {key: value.model_dump(mode="json") for key, value in records.items()},
                indent=2,
                ensure_ascii=False,
            )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            handle, temp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
            os.replace(temp_name, self.path)

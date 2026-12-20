import json
import os
import tempfile
import threading
import time
from pathlib import Path

from cockpit.chat.models import ChatRecord


class ChatStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "chats.json"
        self.lock = threading.Lock()

    def load(self) -> dict[str, ChatRecord]:
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return {}
        try:
            raw = json.loads(text)
            return {key: ChatRecord.model_validate(value) for key, value in raw.items()}
        except (ValueError, AttributeError):
            self.back_up()
            return {}

    def back_up(self) -> None:
        backup = self.path.with_name(f"chats.corrupt-{time.time_ns()}.json")
        try:
            os.replace(self.path, backup)
        except OSError:
            return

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

import os
import time
from pathlib import Path

from cockpit.ingest.models import RawDocument
from cockpit.settings import Settings


class Sleeper:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        heartbeat = Path(os.environ["FAKE_HEARTBEAT"])
        while True:
            heartbeat.write_text(str(time.time()), encoding="utf-8")
            time.sleep(0.05)


class Crasher:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        raise RuntimeError("model exploded")

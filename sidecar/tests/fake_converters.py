import os
import time
from pathlib import Path

from cockpit.ingest.models import RawBlock, RawDocument
from cockpit.settings import Settings

TEXTS = [
    ("# Wykład o entropii", "section_header", 1, [[72.0, 68.0, 298.0, 86.0]]),
    ("Pierwsza zasada: energia jest zachowana.", "text", 1, [[72.0, 103.0, 411.0, 132.0]]),
    ("- zażółć gęślą jaźń", "list_item", 2, [[72.0, 70.0, 300.0, 90.0]]),
    ("Koniec notatek.", "text", 2, [[72.0, 100.0, 200.0, 120.0]]),
]


class Fake:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        is_pdf = path.suffix.lower() == ".pdf"
        blocks = [
            RawBlock(
                text=text,
                kind=kind,
                page=page if is_pdf else None,
                bboxes=boxes if is_pdf else [],
                self_ref=f"#/texts/{index}",
            )
            for index, (text, kind, page, boxes) in enumerate(TEXTS)
        ]
        return RawDocument(
            pages=2 if is_pdf else None,
            parser="fake 1.0",
            blocks=blocks,
            docling_json='{"name": "fake"}',
        )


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


class Picky(Fake):
    def convert(self, path: Path, ocr: bool) -> RawDocument:
        if "bad" in path.name:
            raise RuntimeError(f"cannot read {path}")
        return super().convert(path, ocr)


class Blank:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        return RawDocument(pages=None, parser="fake 1.0", blocks=[], docling_json=None)

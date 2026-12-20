import os
import tempfile
import threading
from pathlib import Path

from cockpit.flashcards.format import TAG_PREFIX, Card, Document
from cockpit.flashcards.models import CardRecord, NewCard
from cockpit.vault.paths import safe_join, safe_name, slugify

WRITE_LOCK = threading.Lock()


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8", newline="") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp_name, path)


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8") if path.is_file() else ""


def record_of(course: str, deck: str, card: Card) -> CardRecord:
    return CardRecord(
        id=card.id,
        course=course,
        deck=deck,
        front=card.front,
        back=card.back,
        source=card.source,
    )


class CardStore:
    def __init__(self, vault: Path, courses_dir: str) -> None:
        self.root = safe_join(vault, courses_dir)

    def course_dir(self, course: str) -> Path:
        folder = safe_join(self.root, safe_name(course))
        if not folder.is_dir():
            raise LookupError("Unknown course")
        return folder

    def deck_files(self, course: str) -> list[Path]:
        return sorted((self.course_dir(course) / "Flashcards").glob("*.md"))

    def add(self, course: str, deck: str, cards: list[NewCard]) -> list[CardRecord]:
        path = safe_join(self.course_dir(course) / "Flashcards", safe_name(deck) + ".md")
        tag = f"{TAG_PREFIX}{slugify(course)}/{slugify(deck)}"
        with WRITE_LOCK:
            document = Document(read_text(path))
            document.assign_ids()
            added = document.append(cards, tag)
            write_atomic(path, document.text())
        return [record_of(course, path.stem, card) for card in document.cards if card.id in added]

    def assign_ids(self, course: str) -> None:
        with WRITE_LOCK:
            for path in self.deck_files(course):
                text = read_text(path)
                document = Document(text)
                document.assign_ids()
                if document.text() != text:
                    write_atomic(path, document.text())

    def update(self, card_id: str, front: str, back: str) -> CardRecord:
        with WRITE_LOCK:
            for course in sorted(entry.name for entry in self.root.iterdir() if entry.is_dir()):
                for path in self.deck_files(course):
                    text = read_text(path)
                    if card_id not in text:
                        continue
                    document = Document(text)
                    document.assign_ids()
                    target = next((card for card in document.cards if card.id == card_id), None)
                    if target is None:
                        continue
                    document.replace(target, front, back)
                    write_atomic(path, document.text())
                    updated = next(card for card in document.cards if card.id == card_id)
                    return record_of(course, path.stem, updated)
        raise LookupError("Unknown card")

    def list(self, course: str) -> list[CardRecord]:
        return [
            record_of(course, path.stem, card)
            for path in self.deck_files(course)
            for card in Document(read_text(path)).cards
        ]

import hashlib
import re
from pathlib import Path

from cockpit.index.chunker import pack_blocks
from cockpit.index.indexer import ChunkMaker, DocumentRecord
from cockpit.index.models import Chunk
from cockpit.index.schema import NOTE
from cockpit.ingest.models import Block
from cockpit.settings import Settings
from cockpit.vault.courses import FRONT_MATTER, list_courses, read_front_matter

EXCLUDED = (("Sources", "_files"), ("Chats",), ("Flashcards",))
FENCE = re.compile(r"\s*(```|~~~)")
HEADING_LINE = re.compile(r"#{1,6} +\S")
LIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+")


def note_blocks(text: str) -> list[Block]:
    match = FRONT_MATTER.match(text)
    blocks: list[Block] = []
    current: list = []
    fence = ""

    def close() -> None:
        if current:
            start, end, kind = current
            blocks.append(
                Block(
                    block_id=f"n{len(blocks)}",
                    page=None,
                    bboxes=[],
                    md_start=start,
                    md_end=end,
                    kind=kind,
                )
            )
            current.clear()

    def begin(start: int, end: int, kind: str) -> None:
        close()
        current.extend([start, end, kind])

    position = match.end() if match else 0
    for line in text[position:].splitlines(keepends=True):
        start = position + len(line) - len(line.lstrip())
        end = position + len(line.rstrip())
        position += len(line)
        opening = FENCE.match(line)
        if fence:
            if line.strip():
                current[1] = end
            if line.lstrip().startswith(fence):
                fence = ""
                close()
        elif not line.strip():
            close()
        elif opening:
            fence = opening.group(1)
            begin(start, end, "code")
        elif HEADING_LINE.match(line):
            begin(start, end, "heading")
            close()
        elif LIST_ITEM.match(line):
            begin(start, end, "list")
        elif current and (current[2] == "paragraph" or line[0] in " \t"):
            current[1] = end
        else:
            begin(start, end, "paragraph")
    close()
    return blocks


def note_doc_id(relative_path: str) -> str:
    return "note:" + hashlib.sha1(relative_path.encode("utf-8")).hexdigest()


def is_note_path(path: Path, vault: Path, courses_dir: str) -> bool:
    try:
        parts = path.relative_to(vault / courses_dir).parts
    except ValueError:
        return False
    if len(parts) < 2 or path.suffix != ".md":
        return False
    return not any(parts[1 : 1 + len(prefix)] == prefix for prefix in EXCLUDED)


def note_item(
    vault: Path, courses_dir: str, markdown: Path, settings: Settings
) -> tuple[DocumentRecord, ChunkMaker] | None:
    if not is_note_path(markdown, vault, courses_dir) or not markdown.is_file():
        return None
    if "doc_id" in read_front_matter(markdown):
        return None
    relative = markdown.relative_to(vault).as_posix()
    course = markdown.relative_to(vault / courses_dir).parts[0]
    data = markdown.read_bytes()
    doc_id = note_doc_id(relative)
    record = DocumentRecord(
        doc_id=doc_id,
        course=course,
        path=relative,
        kind=NOTE,
        sha256=hashlib.sha256(data).hexdigest(),
        title=markdown.stem,
    )

    def make_chunks() -> list[Chunk]:
        text = data.decode("utf-8")
        blocks = note_blocks(text)
        return pack_blocks(
            doc_id, course, text, blocks, settings.pack_target_chars, settings.pack_overlap_blocks
        )

    return record, make_chunks


def note_items(
    vault: Path, courses_dir: str, settings: Settings
) -> list[tuple[DocumentRecord, ChunkMaker]]:
    items = []
    for course in list_courses(vault, courses_dir):
        for markdown in sorted((vault / courses_dir / course.name).rglob("*.md")):
            item = note_item(vault, courses_dir, markdown, settings)
            if item is not None:
                items.append(item)
    return items

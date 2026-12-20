from pathlib import Path

from cockpit.index.chunker import hybrid_chunks, pack_blocks
from cockpit.index.indexer import ChunkMaker, DocumentRecord
from cockpit.index.models import Chunk
from cockpit.index.schema import SOURCE
from cockpit.ingest.provenance import body_of, read_provenance
from cockpit.settings import Settings
from cockpit.vault.courses import list_courses, read_front_matter


def source_items(
    vault: Path, courses_dir: str, settings: Settings, chunker=None
) -> list[tuple[DocumentRecord, ChunkMaker]]:
    items = []
    for course in list_courses(vault, courses_dir):
        sources = vault / courses_dir / course.name / "Sources"
        for markdown in sorted(sources.glob("*.md")):
            item = source_item(vault, course.name, markdown, settings, chunker)
            if item is not None:
                items.append(item)
    return items


def source_item(
    vault: Path, course: str, markdown: Path, settings: Settings, chunker=None
) -> tuple[DocumentRecord, ChunkMaker] | None:
    fields = read_front_matter(markdown)
    doc_id = str(fields.get("doc_id", ""))
    provenance = vault / ".cockpit" / "provenance" / f"{doc_id}.json"
    if not doc_id or not provenance.is_file():
        return None
    record = DocumentRecord(
        doc_id=doc_id,
        course=course,
        path=markdown.relative_to(vault).as_posix(),
        kind=SOURCE,
        sha256=doc_id,
        title=str(fields.get("title", markdown.stem)),
    )

    def make_chunks() -> list[Chunk]:
        body = body_of(markdown.read_text(encoding="utf-8"))
        blocks = read_provenance(provenance)
        docling = vault / ".cockpit" / "docling" / f"{doc_id}.json"
        if chunker is not None and docling.is_file():
            try:
                chunks = hybrid_chunks(
                    doc_id, course, body, blocks, docling.read_text(encoding="utf-8"), chunker
                )
            except ValueError:
                chunks = []
            if chunks:
                return chunks
        return pack_blocks(
            doc_id, course, body, blocks, settings.pack_target_chars, settings.pack_overlap_blocks
        )

    return record, make_chunks

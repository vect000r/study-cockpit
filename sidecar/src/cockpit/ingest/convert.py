import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from cockpit.ingest.models import (
    SUPPORTED_SUFFIXES,
    IngestError,
    IngestResult,
    RawDocument,
)
from cockpit.ingest.provenance import HEADER_END, assemble, read_provenance, write_provenance
from cockpit.ingest.worker import DEFAULT_CONVERTER, run_in_child
from cockpit.settings import Settings
from cockpit.vault.courses import read_front_matter
from cockpit.vault.paths import safe_join, safe_name, slugify


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def front_matter(doc_id: str, title: str, source_file: str, raw: RawDocument, when: str) -> str:
    pages = "null" if raw.pages is None else str(raw.pages)
    lines = [
        "---",
        f"doc_id: {doc_id}",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"source_file: {json.dumps(source_file, ensure_ascii=False)}",
        f"pages: {pages}",
        f"parser: {json.dumps(raw.parser)}",
        f"ingested_at: {when}",
    ]
    return "\n".join(lines) + HEADER_END


def find_existing(sources: Path, doc_id: str) -> Path | None:
    if not sources.is_dir():
        return None
    for candidate in sorted(sources.glob("*.md")):
        if read_front_matter(candidate).get("doc_id") == doc_id:
            return candidate
    return None


def free_slug(sources: Path, base: str) -> str:
    slug, number = base, 2
    while (sources / f"{slug}.md").exists():
        slug, number = f"{base}-{number}", number + 1
    return slug


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def convert(
    path: Path,
    course: str,
    vault: Path,
    settings: Settings,
    *,
    courses_dir: str = "Courses",
    ocr: bool = False,
    force: bool = False,
    converter: str = DEFAULT_CONVERTER,
) -> IngestResult:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise IngestError("unsupported_type", "Unsupported file type")
    if not path.is_file():
        raise IngestError("file_missing", "Source file does not exist")
    if path.stat().st_size > settings.ingest_max_file_bytes:
        raise IngestError("too_large", "Source file is larger than the size limit")
    course_dir = safe_join(safe_join(vault, courses_dir), safe_name(course))
    if not course_dir.is_dir():
        raise IngestError("course_missing", "Course does not exist")
    sources = course_dir / "Sources"
    sources.mkdir(exist_ok=True)
    doc_id = file_digest(path)
    provenance_path = vault / ".cockpit" / "provenance" / f"{doc_id}.json"
    existing = find_existing(sources, doc_id)
    if existing is not None and provenance_path.is_file() and not force:
        return existing_result(existing, doc_id, course, provenance_path, sources)
    raw = run_in_child(converter, settings, path, ocr, settings.ingest_timeout_seconds)
    title = raw.title or path.stem
    slug = existing.stem if existing else free_slug(sources, slugify(path.stem))
    body, blocks = assemble(raw.blocks)
    if not body.strip():
        raise IngestError("no_text", "No text was found in the file")
    when = datetime.now(UTC).isoformat(timespec="seconds")
    markdown_path = sources / f"{slug}.md"
    source_path = sources / "_files" / f"{slug}{suffix}"
    write_text(markdown_path, front_matter(doc_id, title, path.name, raw, when) + body)
    source_path.parent.mkdir(exist_ok=True)
    shutil.copyfile(path, source_path)
    write_provenance(provenance_path, blocks)
    if raw.docling_json is not None:
        write_text(vault / ".cockpit" / "docling" / f"{doc_id}.json", raw.docling_json)
    return IngestResult(
        doc_id=doc_id,
        course=course,
        title=title,
        slug=slug,
        markdown_path=markdown_path,
        source_path=source_path,
        provenance_path=provenance_path,
        pages=raw.pages,
        parser=raw.parser,
        blocks=blocks,
    )


def existing_result(
    markdown_path: Path, doc_id: str, course: str, provenance_path: Path, sources: Path
) -> IngestResult:
    fields = read_front_matter(markdown_path)
    pages = fields.get("pages")
    source_files = sorted((sources / "_files").glob(f"{markdown_path.stem}.*"))
    return IngestResult(
        doc_id=doc_id,
        course=course,
        title=str(fields.get("title", markdown_path.stem)),
        slug=markdown_path.stem,
        markdown_path=markdown_path,
        source_path=source_files[0] if source_files else markdown_path,
        provenance_path=provenance_path,
        pages=int(pages) if isinstance(pages, str) and pages.isdigit() else None,
        parser=str(fields.get("parser", "")),
        blocks=read_provenance(provenance_path),
        skipped=True,
    )

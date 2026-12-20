import hashlib
import json
import shutil
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from cockpit.ingest.models import (
    PDF_SUFFIX,
    SUPPORTED_SUFFIXES,
    IngestError,
    IngestResult,
    RawBlock,
    RawDocument,
)
from cockpit.ingest.provenance import HEADER_END, assemble, read_provenance, write_provenance
from cockpit.ingest.worker import DEFAULT_CONVERTER, run_in_child
from cockpit.settings import Settings
from cockpit.vault.courses import parse_front_matter
from cockpit.vault.paths import safe_join, safe_name, slugify

SKIPPED_LABELS = {"page_header", "page_footer"}
TESSERACT_CODES = {"pl": "pol", "en": "eng"}


def tesseract_languages(codes: list[str]) -> list[str]:
    return [TESSERACT_CODES.get(code, code) for code in codes]


def ocr_options(settings: Settings):
    from docling.datamodel.pipeline_options import EasyOcrOptions, TesseractCliOcrOptions

    if settings.ocr_engine == "tesseract":
        if shutil.which("tesseract") is None:
            raise IngestError("OCR engine tesseract is selected but it is not on PATH")
        return TesseractCliOcrOptions(lang=tesseract_languages(settings.ocr_languages))
    return EasyOcrOptions(
        lang=settings.ocr_languages,
        model_storage_directory=str(settings.data_dir / "models" / "easyocr"),
    )


def item_markdown(item, document) -> str | None:
    from docling_core.types.doc import (
        CodeItem,
        FormulaItem,
        ListItem,
        PictureItem,
        SectionHeaderItem,
        TableItem,
        TitleItem,
    )

    if isinstance(item, PictureItem):
        return None
    if isinstance(item, TableItem):
        return item.export_to_markdown(doc=document)
    text = getattr(item, "text", "")
    if getattr(item, "label", None) in SKIPPED_LABELS or not text.strip():
        return None
    if isinstance(item, TitleItem):
        return f"# {text}"
    if isinstance(item, SectionHeaderItem):
        return f"{'#' * min(item.level + 1, 6)} {text}"
    if isinstance(item, ListItem):
        return f"{'1.' if item.enumerated else '-'} {text}"
    if isinstance(item, CodeItem):
        return f"```\n{text}\n```"
    if isinstance(item, FormulaItem):
        return f"$$\n{text}\n$$"
    return text


def item_geometry(item, document, is_pdf: bool) -> tuple[int | None, list[list[float]]]:
    if not is_pdf or not item.prov:
        return None, []
    page = item.prov[0].page_no
    height = document.pages[page].size.height
    boxes = []
    for prov in item.prov:
        if prov.page_no == page:
            top_left = prov.bbox.to_top_left_origin(height)
            boxes.append([top_left.l, top_left.t, top_left.r, top_left.b])
    return page, boxes


class DoclingConverter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def convert(self, path: Path, ocr: bool) -> RawDocument:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        options = PdfPipelineOptions(do_ocr=ocr)
        if ocr:
            options.ocr_options = ocr_options(self.settings)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        document = converter.convert(
            path,
            max_num_pages=self.settings.ingest_max_pages,
            max_file_size=self.settings.ingest_max_file_bytes,
        ).document
        is_pdf = path.suffix.lower() == PDF_SUFFIX
        blocks = []
        for item, _ in document.iterate_items():
            markdown = item_markdown(item, document)
            if markdown is None:
                continue
            page, boxes = item_geometry(item, document, is_pdf)
            blocks.append(
                RawBlock(
                    text=markdown,
                    kind=str(getattr(item, "label", "text")),
                    page=page,
                    bboxes=boxes,
                    self_ref=item.self_ref,
                )
            )
        return RawDocument(
            title=document.name if document.name and document.name != path.stem else None,
            pages=len(document.pages) if is_pdf else None,
            parser=f"docling {version('docling')}",
            blocks=blocks,
            docling_json=json.dumps(document.export_to_dict(), ensure_ascii=False),
        )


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
        with candidate.open(encoding="utf-8", newline="") as stream:
            head = stream.read(1024)
        if parse_front_matter(head).get("doc_id") == doc_id:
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
        raise IngestError(f"Unsupported file type: {suffix or 'none'}")
    if not path.is_file():
        raise IngestError("Source file does not exist")
    if path.stat().st_size > settings.ingest_max_file_bytes:
        raise IngestError("Source file is larger than the size limit")
    course_dir = safe_join(safe_join(vault, courses_dir), safe_name(course))
    if not course_dir.is_dir():
        raise IngestError("Course does not exist")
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
    with markdown_path.open(encoding="utf-8", newline="") as stream:
        fields = parse_front_matter(stream.read())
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

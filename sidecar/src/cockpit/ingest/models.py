from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

SUPPORTED_SUFFIXES = (
    ".pdf",
    ".docx",
    ".pptx",
    ".html",
    ".htm",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
)
PDF_SUFFIX = ".pdf"


class IngestError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class RawBlock(BaseModel):
    text: str
    kind: str
    page: int | None = None
    bboxes: list[list[float]] = []
    self_ref: str | None = None


class RawDocument(BaseModel):
    title: str | None = None
    pages: int | None = None
    parser: str
    blocks: list[RawBlock]
    docling_json: str | None = None


class Block(BaseModel):
    block_id: str
    page: int | None
    bboxes: list[list[float]]
    md_start: int
    md_end: int
    kind: str
    self_ref: str | None = None


class IngestResult(BaseModel):
    doc_id: str
    course: str
    title: str
    slug: str
    markdown_path: Path
    source_path: Path
    provenance_path: Path
    pages: int | None
    parser: str
    blocks: list[Block]
    skipped: bool = False


class Converter(Protocol):
    def convert(self, path: Path, ocr: bool) -> RawDocument: ...

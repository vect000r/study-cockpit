from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

PDF_SUFFIX = ".pdf"


class IngestError(Exception):
    pass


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


class Converter(Protocol):
    def convert(self, path: Path, ocr: bool) -> RawDocument: ...

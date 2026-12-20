from pydantic import BaseModel


class Span(BaseModel):
    md_start: int
    md_end: int
    page: int | None = None
    bboxes: list[list[float]] = []


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    course: str
    text: str
    embed_text: str
    heading_path: list[str]
    spans: list[Span]

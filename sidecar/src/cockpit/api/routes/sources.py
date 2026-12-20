import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit.api.routes.courses import vault_of
from cockpit.vault.courses import read_front_matter
from cockpit.vault.paths import safe_join, safe_name

router = APIRouter()
DOC_ID = re.compile(r"[0-9a-f]{64}")


class Source(BaseModel):
    doc_id: str
    course: str
    slug: str
    title: str
    source_file: str
    pages: int | None
    parser: str
    ingested_at: str


def read_source(markdown: Path, course: str) -> Source | None:
    fields = read_front_matter(markdown)
    doc_id = fields.get("doc_id")
    if not isinstance(doc_id, str) or not DOC_ID.fullmatch(doc_id):
        return None
    pages = fields.get("pages")
    return Source(
        doc_id=doc_id,
        course=course,
        slug=markdown.stem,
        title=str(fields.get("title", markdown.stem)),
        source_file=str(fields.get("source_file", "")),
        pages=int(pages) if isinstance(pages, str) and pages.isdigit() else None,
        parser=str(fields.get("parser", "")),
        ingested_at=str(fields.get("ingested_at", "")),
    )


def course_sources(root: Path, course: str) -> list[Source]:
    sources = root / course / "Sources"
    found = (read_source(path, course) for path in sorted(sources.glob("*.md")))
    return [item for item in found if item is not None]


@router.get("/sources")
def list_sources(request: Request, course: str) -> list[Source]:
    vault, courses_dir = vault_of(request)
    try:
        root = safe_join(vault, courses_dir)
        safe_name(course)
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Unknown course") from error
    if not (root / course).is_dir():
        raise HTTPException(status_code=404, detail="Unknown course")
    return course_sources(root, course)


def find_source(doc_id: str, request: Request) -> Source:
    if not DOC_ID.fullmatch(doc_id):
        raise HTTPException(status_code=404, detail="Unknown source")
    vault, courses_dir = vault_of(request)
    root = safe_join(vault, courses_dir)
    if not root.is_dir():
        raise HTTPException(status_code=404, detail="Unknown source")
    for folder in sorted(entry for entry in root.iterdir() if entry.is_dir()):
        for source in course_sources(root, folder.name):
            if source.doc_id == doc_id:
                return source
    raise HTTPException(status_code=404, detail="Unknown source")


@router.get("/sources/{doc_id}")
def get_source(doc_id: str, request: Request) -> Source:
    return find_source(doc_id, request)

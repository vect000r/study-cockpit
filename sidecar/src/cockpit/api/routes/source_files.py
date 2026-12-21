from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse

from cockpit.api.routes.courses import vault_of
from cockpit.api.routes.sources import Source, find_source
from cockpit.vault.courses import FRONT_MATTER
from cockpit.vault.paths import safe_join

router = APIRouter()

MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
}
# Ingested files are untrusted: never let a browser run them in the sidecar origin.
SAFE_HEADERS = {
    "Content-Security-Policy": "sandbox; default-src 'none'",
    "X-Content-Type-Options": "nosniff",
}


def sources_dir(source: Source, request: Request) -> Path:
    vault, courses_dir = vault_of(request)
    try:
        return safe_join(safe_join(vault, courses_dir), f"{source.course}/Sources")
    except ValueError as error:
        raise HTTPException(status_code=404, detail="Unknown source") from error


@router.get("/sources/{doc_id}/file")
def source_file(doc_id: str, request: Request) -> FileResponse:
    source = find_source(doc_id, request)
    files = sources_dir(source, request) / "_files"
    for suffix, media_type in MEDIA_TYPES.items():
        candidate = files / f"{source.slug}{suffix}"
        if candidate.is_file() and candidate.resolve().parent == files.resolve():
            return FileResponse(candidate, media_type=media_type, headers=SAFE_HEADERS)
    raise HTTPException(status_code=404, detail="Original file is missing")


@router.get("/sources/{doc_id}/markdown")
def source_markdown(doc_id: str, request: Request) -> PlainTextResponse:
    source = find_source(doc_id, request)
    path = sources_dir(source, request) / f"{source.slug}.md"
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            text = stream.read()
    except OSError as error:
        raise HTTPException(status_code=404, detail="Unknown source") from error
    header = FRONT_MATTER.match(text)
    body = text[header.end() :].lstrip("\r\n") if header else text
    return PlainTextResponse(body)

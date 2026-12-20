from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from cockpit.api.routes.courses import vault_of
from cockpit.index.search import DEFAULT_K, Hit, search
from cockpit.index.service import IndexService, IndexStatus
from cockpit.vault.courses import list_courses

router = APIRouter()


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    scope: list[str] | None = None
    k: int = Field(DEFAULT_K, ge=1, le=50)


def service_of(request: Request) -> IndexService:
    vault_of(request)
    return request.app.state.index


@router.post("/search")
def run_search(body: SearchRequest, request: Request) -> list[Hit]:
    service = service_of(request)
    vault, courses_dir = vault_of(request)
    known = {course.name for course in list_courses(vault, courses_dir)}
    store, embedder, _ = service.open()
    try:
        return search(store, embedder, body.query, body.scope, known, body.k)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Unknown course in scope") from error


@router.post("/index/rebuild", status_code=202)
def rebuild(request: Request) -> IndexStatus:
    service = service_of(request)
    if not service.rebuild():
        raise HTTPException(status_code=409, detail="Rebuild already running")
    return service.status()


@router.get("/index/status")
def status(request: Request) -> IndexStatus:
    return service_of(request).status()

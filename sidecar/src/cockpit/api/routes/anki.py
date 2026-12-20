from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from cockpit.anki.apkg import build_package
from cockpit.anki.connect import AnkiConnect, AnkiError
from cockpit.anki.sync import SyncReport, load_state, record_sync, run_sync
from cockpit.api.routes.courses import vault_of
from cockpit.flashcards.models import CardRecord
from cockpit.flashcards.store import CardStore
from cockpit.vault.courses import list_courses

router = APIRouter()


class CourseRequest(BaseModel):
    course: str


class ExportRequest(CourseRequest):
    path: str
    overwrite: bool = False


class SyncStatus(BaseModel):
    synced_at: str | None


class ExportResult(BaseModel):
    path: str
    notes: int


def course_cards(request: Request, course: str) -> tuple[str, list[CardRecord]]:
    vault, courses_dir = vault_of(request)
    titles = {entry.name: entry.title for entry in list_courses(vault, courses_dir)}
    if course not in titles:
        raise HTTPException(status_code=404, detail="Unknown course")
    store = CardStore(vault, courses_dir)
    store.assign_ids(course)
    return titles[course], store.list(course)


def export_target(request: Request, raw: str) -> Path:
    vault, _ = vault_of(request)
    target = Path(raw)
    inside_vault = target.is_absolute() and vault.resolve() in target.resolve().parents
    if not target.is_absolute() or target.suffix != ".apkg" or inside_vault:
        raise HTTPException(status_code=422, detail="Invalid export path")
    if not target.parent.is_dir():
        raise HTTPException(status_code=422, detail="Invalid export path")
    return target


@router.get("/anki/status")
def status(course: str, request: Request) -> SyncStatus:
    course_cards(request, course)
    return SyncStatus(synced_at=load_state(request.app.state.settings.data_dir).get(course))


@router.post("/anki/sync")
def sync(body: CourseRequest, request: Request) -> SyncReport:
    title, cards = course_cards(request, body.course)
    try:
        report = run_sync(AnkiConnect(), title, cards)
    except AnkiError as error:
        status = 503 if error.code == "anki_unreachable" else 502
        raise HTTPException(status_code=status, detail=error.code) from error
    report.synced_at = record_sync(request.app.state.settings.data_dir, body.course)
    return report


@router.post("/anki/export")
def export(body: ExportRequest, request: Request) -> ExportResult:
    target = export_target(request, body.path)
    if target.exists() and not body.overwrite:
        raise HTTPException(status_code=409, detail="export_exists")
    title, cards = course_cards(request, body.course)
    return ExportResult(path=str(target), notes=build_package(title, cards, target))

import asyncio
import json
import queue
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from cockpit.api.routes.courses import vault_of
from cockpit.ingest.jobs import Job, JobQueue
from cockpit.ingest.models import SUPPORTED_SUFFIXES
from cockpit.vault.paths import safe_join, safe_name

router = APIRouter()


class IngestRequest(BaseModel):
    course: str
    paths: list[Path]
    ocr: bool = False


class Submitted(BaseModel):
    job_ids: list[str]


def job_queue(request: Request) -> JobQueue:
    return request.app.state.jobs


def course_exists(request: Request, course: str) -> bool:
    vault, courses_dir = vault_of(request)
    try:
        folder = safe_join(safe_join(vault, courses_dir), safe_name(course))
    except ValueError:
        return False
    return folder.is_dir()


@router.post("/ingest", status_code=202)
def submit(body: IngestRequest, request: Request) -> Submitted:
    if not course_exists(request, body.course):
        raise HTTPException(status_code=404, detail="Unknown course")
    if not body.paths:
        raise HTTPException(status_code=422, detail="No files")
    for path in body.paths:
        if not path.is_absolute() or not path.is_file():
            raise HTTPException(status_code=422, detail="Not a file")
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise HTTPException(status_code=422, detail="Unsupported file type")
    jobs = job_queue(request).submit(body.course, body.paths, body.ocr)
    return Submitted(job_ids=[job.id for job in jobs])


@router.get("/ingest/jobs")
def list_jobs(request: Request) -> list[Job]:
    return job_queue(request).jobs()


def frame(job: Job) -> str:
    return f"event: job\ndata: {json.dumps(job.model_dump(mode='json'))}\n\n"


KEEPALIVE_S = 15.0


async def stream(jobs: JobQueue, until_idle: bool) -> AsyncIterator[str]:
    events = jobs.subscribe()
    try:
        for job in jobs.jobs():
            yield frame(job)
        quiet = 0.0
        while not (until_idle and jobs.idle() and events.empty()):
            # Short waits keep worker threads free, so the sidecar can exit promptly.
            wait = 0.2 if until_idle else 1.0
            try:
                job = await asyncio.to_thread(events.get, True, wait)
            except queue.Empty:
                quiet += wait
                if not until_idle and quiet >= KEEPALIVE_S:
                    quiet = 0.0
                    yield ": keepalive\n\n"
                continue
            quiet = 0.0
            yield frame(job)
    finally:
        jobs.unsubscribe(events)


@router.get("/ingest/events")
def events(request: Request, until_idle: bool = False) -> StreamingResponse:
    return StreamingResponse(stream(job_queue(request), until_idle), media_type="text/event-stream")

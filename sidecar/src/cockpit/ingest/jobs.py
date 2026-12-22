import logging
import queue
import threading
import uuid
from collections.abc import Callable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from cockpit.ingest.models import IngestError, IngestResult

log = logging.getLogger(__name__)

IngestRunner = Callable[[Path, str, bool], IngestResult]
DoneHook = Callable[[IngestResult], None]


class JobState(StrEnum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Job(BaseModel):
    id: str
    course: str
    file_name: str
    state: JobState = JobState.queued
    error_code: str | None = None
    doc_id: str | None = None


class JobQueue:
    def __init__(
        self,
        run: IngestRunner,
        on_done: DoneHook | None = None,
        before_run: Callable[[], None] | None = None,
    ) -> None:
        self.run = run
        self.on_done = on_done
        self.before_run = before_run
        self.pending: queue.Queue[tuple[Job, Path, bool]] = queue.Queue()
        self.table: dict[str, Job] = {}
        self.subscribers: list[queue.Queue[Job]] = []
        self.lock = threading.Lock()
        self.worker: threading.Thread | None = None

    def submit(self, course: str, paths: list[Path], ocr: bool) -> list[Job]:
        created = [Job(id=uuid.uuid4().hex, course=course, file_name=path.name) for path in paths]
        with self.lock:
            for job, path in zip(created, paths, strict=True):
                self.table[job.id] = job
                self.pending.put((job, path, ocr))
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self.work, daemon=True)
                self.worker.start()
        for job in created:
            self.publish(job)
        return created

    def jobs(self) -> list[Job]:
        with self.lock:
            return [job.model_copy() for job in self.table.values()]

    def idle(self) -> bool:
        with self.lock:
            return all(job.state in (JobState.done, JobState.failed) for job in self.table.values())

    def subscribe(self) -> queue.Queue[Job]:
        events: queue.Queue[Job] = queue.Queue()
        with self.lock:
            self.subscribers.append(events)
        return events

    def unsubscribe(self, events: queue.Queue[Job]) -> None:
        with self.lock:
            self.subscribers.remove(events)

    def publish(self, job: Job) -> None:
        with self.lock:
            snapshot = job.model_copy()
            for events in self.subscribers:
                events.put(snapshot)

    def work(self) -> None:
        while True:
            try:
                job, path, ocr = self.pending.get(timeout=1)
            except queue.Empty:
                with self.lock:
                    if self.pending.empty():
                        self.worker = None
                        return
                continue
            self.update(job, JobState.running)
            if self.before_run is not None:
                self.before_run()
            try:
                result = self.run(path, job.course, ocr)
            except IngestError as error:
                self.update(job, JobState.failed, error_code=error.code)
                continue
            except Exception:
                log.exception("ingest failed for %s", path.name)
                self.update(job, JobState.failed, error_code="internal")
                continue
            if self.on_done is not None:
                try:
                    self.on_done(result)
                except Exception:
                    log.exception("indexing failed for %s", path.name)
                    self.update(job, JobState.failed, error_code="index_failed")
                    continue
            self.update(job, JobState.done, doc_id=result.doc_id)

    def update(self, job: Job, state: JobState, **fields: str) -> None:
        with self.lock:
            job.state = state
            for name, value in fields.items():
                setattr(job, name, value)
        self.publish(job)

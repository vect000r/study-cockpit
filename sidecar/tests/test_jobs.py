import time
from pathlib import Path

from cockpit.ingest.jobs import JobQueue, JobState
from cockpit.ingest.models import IngestResult


def result(path: Path, course: str, _: bool) -> IngestResult:
    return IngestResult(
        doc_id="d" * 64,
        course=course,
        title=path.stem,
        slug=path.stem,
        markdown_path=path,
        source_path=path,
        provenance_path=path,
        pages=None,
        parser="fake",
        blocks=[],
    )


def wait_for(queue: JobQueue, count: int) -> None:
    for _ in range(100):
        jobs = queue.jobs()
        if len(jobs) == count and all(
            job.state in (JobState.done, JobState.failed) for job in jobs
        ):
            return
        time.sleep(0.05)
    raise AssertionError("jobs did not finish")


def test_submit_after_worker_idle_exit_still_runs():
    queue = JobQueue(result)
    queue.submit("c", [Path("a.pdf")], False)
    wait_for(queue, 1)
    for _ in range(100):
        if queue.worker is None:
            break
        time.sleep(0.05)
    assert queue.worker is None
    queue.submit("c", [Path("b.pdf")], False)
    wait_for(queue, 2)
    assert [job.state for job in queue.jobs()] == [JobState.done, JobState.done]


def test_failing_done_hook_does_not_stop_the_worker():
    def hook(_: IngestResult) -> None:
        raise RuntimeError

    queue = JobQueue(result, on_done=hook)
    queue.submit("c", [Path("a.pdf"), Path("b.pdf")], False)
    wait_for(queue, 2)
    jobs = queue.jobs()
    assert [job.state for job in jobs] == [JobState.failed, JobState.failed]
    assert [job.error_code for job in jobs] == ["index_failed", "index_failed"]


def test_before_run_hook_runs_before_each_conversion():
    events: list[str] = []

    def run(path: Path, course: str, ocr: bool) -> IngestResult:
        events.append(f"run {path.name}")
        return result(path, course, ocr)

    queue = JobQueue(run, before_run=lambda: events.append("release"))
    queue.submit("c", [Path("a.pdf"), Path("b.pdf")], False)
    wait_for(queue, 2)
    assert events == ["release", "run a.pdf", "release", "run b.pdf"]

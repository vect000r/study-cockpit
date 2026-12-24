import asyncio
import hashlib
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from cockpit.eval import index_fixture
from cockpit.eval.acse_eval import AcseEval, AcseOptions, evaluate_acse
from cockpit.eval.acse_samplers import BackendSampler, MockSampler
from cockpit.eval.answer_eval import AnswerEval, evaluate_answers
from cockpit.eval.answers import BackendMaker, EvalSession, claude_backend_maker
from cockpit.eval.golden import load_golden
from cockpit.eval.mock_backend import MockChatBackend, load_script
from cockpit.eval.models import GoldenSet
from cockpit.eval.retrieval import DEFAULT_KS, RetrievalResult, evaluate_retrieval
from cockpit.index.embedder import DEFAULT_MODEL
from cockpit.llm.backend import ChatBackend
from cockpit.llm.claude_cli import ClaudeCliBackend, RunLimiter
from cockpit.settings import Settings

SCHEMA_VERSION = 1
RESULTS_FILE = "results.json"


class EvalOptions(BaseModel):
    golden: Path
    vault: Path | None = None
    embedder: str = "hash"
    model: str = DEFAULT_MODEL
    backend: str = "mock"
    judge: bool = False
    ks: tuple[int, ...] = DEFAULT_KS
    limit: int | None = None
    acse: bool = False
    samples: int = 10


class RunMeta(BaseModel):
    schema_version: int = SCHEMA_VERSION
    git_sha: str
    date: str
    embedder: str
    model: str
    backend: str
    judge: bool
    golden_file: str
    golden_sha256: str
    limit: int | None = None


class EvalResults(BaseModel):
    meta: RunMeta
    retrieval: RetrievalResult
    answers: AnswerEval
    acse: AcseEval | None = None


def git_sha() -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return done.stdout.strip() or "unknown"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vault_for(options: EvalOptions, golden: GoldenSet) -> Path:
    return (options.vault or options.golden.parent / golden.vault).resolve()


def mock_maker(options: EvalOptions) -> BackendMaker:
    script = load_script(options.golden.with_name(f"{options.golden.stem}_answers.yaml"))
    return lambda item, session: MockChatBackend(
        script, item.id, session.search, session.find_chunks
    )


def judge_backend(session: EvalSession, limiter: RunLimiter) -> ChatBackend:
    return ClaudeCliBackend(Settings(), lambda: session.vault, limiter)


async def run_eval(options: EvalOptions) -> EvalResults:
    golden = load_golden(options.golden)
    vault = vault_for(options, golden)
    embedder = index_fixture.make_embedder(options.embedder, options.model)
    store = index_fixture.build(vault, embedder, model=options.model)
    retrieval = evaluate_retrieval(golden, store, embedder, options.ks, name=options.embedder)
    real = options.backend == "claude"
    limiter = RunLimiter(Settings().chat_runs_per_hour)
    maker = claude_backend_maker(Settings(), limiter) if real else mock_maker(options)
    with tempfile.TemporaryDirectory(prefix="cockpit-eval-run-") as workdir:
        session = EvalSession(
            vault,
            Path(workdir).resolve(),
            embedder,
            maker,
            model=options.model if real else "eval",
            models_from=Settings().data_dir / "models" if real else None,
        )
        judge = judge_backend(session, limiter) if options.judge else None
        with session.activate():
            answers = await evaluate_answers(session, golden.items, options.limit, judge)
            acse = None
            if options.acse:
                sampler = BackendSampler(session) if real else MockSampler(golden.items)
                acse = await evaluate_acse(
                    golden.items,
                    sampler,
                    embedder,
                    AcseOptions(samples=options.samples),
                    options.limit,
                )
    meta = RunMeta(
        git_sha=git_sha(),
        date=datetime.now(UTC).isoformat(timespec="seconds"),
        embedder=options.embedder,
        model=options.model,
        backend=options.backend,
        judge=options.judge,
        golden_file=options.golden.name,
        golden_sha256=file_hash(options.golden),
        limit=options.limit,
    )
    return EvalResults(meta=meta, retrieval=retrieval, answers=answers, acse=acse)


def run_eval_sync(options: EvalOptions) -> EvalResults:
    return asyncio.run(run_eval(options))


def write_results(results: EvalResults, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / RESULTS_FILE
    path.write_text(results.model_dump_json(indent=2), encoding="utf-8")
    return path


def read_results(path: Path) -> EvalResults:
    return EvalResults.model_validate_json(path.read_text(encoding="utf-8"))

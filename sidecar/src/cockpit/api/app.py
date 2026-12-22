from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cockpit import __version__
from cockpit.api import health
from cockpit.api.routes import (
    anki,
    calendars,
    cards,
    chat,
    config,
    courses,
    deadlines,
    google,
    ingest,
    llm,
    overview,
    repos,
    search,
    setup,
    source_files,
    sources,
)
from cockpit.api.routes.google import GoogleFlow
from cockpit.api.routes.llm import stored_key
from cockpit.api.security import ALLOWED_ORIGINS, HostGuard, TokenGuard, allowed_hosts
from cockpit.chat.service import ChatService
from cockpit.chat.state import ChatStore
from cockpit.config.store import ConfigStore
from cockpit.index.chunker import make_hybrid_chunker
from cockpit.index.embedder import Embedder, QwenEmbedder
from cockpit.index.service import IndexService
from cockpit.ingest.convert import convert
from cockpit.ingest.jobs import JobQueue
from cockpit.ingest.models import IngestError, IngestResult
from cockpit.ingest.worker import DEFAULT_CONVERTER
from cockpit.integrations.gcal.calendar import CalendarApi
from cockpit.integrations.gcal.deadlines import DeadlineService
from cockpit.integrations.gcal.external import ExternalCalendars
from cockpit.integrations.gcal.tokens import GoogleTokens
from cockpit.llm.backend import ChatBackend
from cockpit.llm.claude_cli import ClaudeCliBackend, RunLimiter
from cockpit.settings import Settings


def create_app(
    token: str,
    port: int,
    settings: Settings | None = None,
    converter: str = DEFAULT_CONVERTER,
    embedder_factory: Callable[[str], Embedder] | None = None,
    chunker_factory: Callable[[str], object] | None = None,
    backend_factory: Callable[[], ChatBackend] | None = None,
) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="Study Cockpit sidecar",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    app.state.store = ConfigStore(settings.data_dir)

    def run_ingest(path: Path, course: str, ocr: bool) -> IngestResult:
        config = app.state.store.load()
        vault = config.vault_path or settings.vault_path
        if vault is None:
            raise IngestError("vault_missing", "Vault is not configured")
        return convert(
            path,
            course,
            vault,
            settings,
            courses_dir=config.courses_dir,
            ocr=ocr,
            converter=converter,
        )

    models_dir = settings.data_dir / "models"
    app.state.index = IndexService(
        settings,
        app.state.store.load,
        embedder_factory
        or (
            lambda model: QwenEmbedder(
                model, settings.embedding_dim, settings.embedding_batch_size, models_dir
            )
        ),
        chunker_factory
        or (lambda model: make_hybrid_chunker(model, settings.chunk_max_tokens, models_dir)),
    )
    app.state.jobs = JobQueue(
        run_ingest, app.state.index.on_ingest_done, app.state.index.release_embedder
    )
    app.state.limiter = RunLimiter(settings.chat_runs_per_hour)

    def vault_now() -> Path | None:
        return app.state.store.load().vault_path or settings.vault_path

    app.state.backend_factory = backend_factory or (
        lambda: ClaudeCliBackend(
            settings,
            vault_now,
            app.state.limiter,
            lambda: app.state.store.load().llm_mode,
            stored_key,
        )
    )
    app.state.google = GoogleTokens()
    app.state.google_flow = GoogleFlow()
    calendar_api = CalendarApi(app.state.google)
    app.state.deadlines = DeadlineService(calendar_api, app.state.store)
    app.state.external = ExternalCalendars(calendar_api, app.state.store, app.state.google)
    app.state.deadlines.sources.append(app.state.external.source)
    app.state.chat = ChatService(
        app.state.index, app.state.backend_factory, ChatStore(settings.data_dir)
    )
    app.include_router(health.router)
    app.include_router(config.router)
    app.include_router(courses.router)
    app.include_router(setup.router)
    app.include_router(ingest.router)
    app.include_router(sources.router)
    app.include_router(source_files.router)
    app.include_router(search.router)
    app.include_router(cards.router)
    app.include_router(anki.router)
    app.include_router(chat.router)
    app.include_router(llm.router)
    app.include_router(repos.router)
    app.include_router(google.router)
    app.include_router(deadlines.router)
    app.include_router(calendars.router)
    app.include_router(overview.router)

    @app.exception_handler(Exception)
    async def hide_error(_request: Request, _error: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Internal error"}, status_code=500)

    @app.exception_handler(RequestValidationError)
    async def hide_validation(_request: Request, _error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    app.add_middleware(TokenGuard, token=token)
    app.add_middleware(HostGuard, hosts=allowed_hosts(port))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    return app

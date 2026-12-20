from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cockpit import __version__
from cockpit.api import health
from cockpit.api.security import ALLOWED_ORIGINS, HostGuard, TokenGuard, allowed_hosts


def create_app(token: str, port: int) -> FastAPI:
    app = FastAPI(
        title="Study Cockpit sidecar",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.include_router(health.router)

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

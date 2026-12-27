"""The API: uv run uvicorn app.main:create_app --factory --reload

Run one process only (no --workers): see jobs.py.
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.sessions import SessionMiddleware

from app.agents import ModelClient
from app.api import dev_router, router
from app.config import Settings
from app.jobs import Jobs
from app.login import NotSignedIn
from app.logs import use_json_logs
from app.models import Models
from app.questions import NotAllowed
from app.search import SearchEngine, Tavily
from app.tracing import turn_on_tracing


def create_app(
    settings: Settings | None = None,
    models: ModelClient | None = None,
    engine: SearchEngine | None = None,
    retry_wait: float = 1.0,
) -> FastAPI:
    settings = settings or Settings()
    turn_on_tracing(settings)
    if not settings.is_local:
        use_json_logs()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = create_async_engine(settings.database_url, pool_pre_ping=True)
        app.state.sessions = async_sessionmaker(database, expire_on_commit=False)
        app.state.jobs = Jobs(
            settings,
            app.state.sessions,
            models or Models(settings),
            engine or Tavily(settings),
            retry_wait,
        )
        await app.state.jobs.fail_what_was_running()
        yield
        await app.state.jobs.stop_all()
        await database.dispose()

    docs = (
        {"docs_url": "/api/docs"}
        if settings.is_local
        else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    )
    app = FastAPI(title="Multi Agent AI Research", lifespan=lifespan, **docs)
    app.state.settings = settings
    app.add_middleware(
        SessionMiddleware,
        # On this computer a new secret at every start is fine: it only signs you out.
        secret_key=settings.session_secret.get_secret_value() or secrets.token_urlsafe(32),
        https_only=not settings.is_local,
    )
    app.include_router(router)
    if settings.dev_login:
        app.include_router(dev_router)

    @app.exception_handler(NotAllowed)
    async def not_allowed(request: Request, error: NotAllowed) -> JSONResponse:
        return _problem(error.http_status, error.code, error.message)

    @app.exception_handler(NotSignedIn)
    async def not_signed_in(request: Request, error: NotSignedIn) -> JSONResponse:
        return _problem(401, "not_signed_in", str(error))

    return app


def _problem(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status)

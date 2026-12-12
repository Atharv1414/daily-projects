"""Application factory."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.orm.exc import StaleDataError

from . import __version__
from .api import admin, auth, tickets
from .clock import Clock, SystemClock
from .config import Settings
from .database import init_db, make_engine, make_session_factory
from .errors import DomainError


def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, **extra}})


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    """Build the app with its own engine, so tests and the demo each get an isolated database."""
    settings = settings or Settings.from_env()
    engine = make_engine(settings.database_url)
    init_db(engine)

    app = FastAPI(
        title="Helpdesk Ticketing API",
        version=__version__,
        description="IT service-desk tickets with business-hours SLA clocks, routing and an audit trail.",
    )
    app.state.settings = settings
    app.state.clock = clock or SystemClock()
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)

    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        response = _error(exc.status_code, exc.code, exc.message)
        if headers:
            response.headers.update(headers)
        return response

    @app.exception_handler(StaleDataError)
    async def _stale(_: Request, exc: StaleDataError) -> JSONResponse:  # pragma: no cover - needs a real race
        return _error(412, "version_mismatch", "the ticket was changed by someone else; fetch it again")

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(
            422, "validation_error", "request failed validation", details=jsonable_encoder(exc.errors())
        )

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    app.include_router(auth.router)
    app.include_router(tickets.router)
    app.include_router(admin.router)
    return app

"""HTTP API. Every error leaves as {"error": {"code", "message", "details?"}}."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Engine

from . import __version__, catalogue, quotes, workshop
from .config import Settings
from .db import make_engine, migrate
from .design import Design
from .errors import AppError
from .observability import configure, request_logging
from .pricing import price


class Customer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)


class QuoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    design: Design
    customer: Customer


class QuoteRevise(BaseModel):
    model_config = ConfigDict(extra="forbid")
    design: Design
    note: str = Field(default="", max_length=200)


class BookingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: date


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    clock: Callable[[], date] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    configure(settings.log_level)
    engine = engine or make_engine(settings.database_url)
    migrate(engine)

    def today() -> date:
        if clock is not None:
            return clock()
        return settings.today or date.today()

    app = FastAPI(
        title="Ashgrove Joinery API",
        version=__version__,
        description="Worktop pricing, board nesting, quote revisions and workshop booking.",
    )
    app.state.engine = engine
    app.state.settings = settings
    app.middleware("http")(request_logging)

    @app.exception_handler(AppError)
    async def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(exc.as_dict(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]}
            for e in exc.errors()
        ]
        body = {
            "error": {
                "code": "invalid_request",
                "message": "Check the highlighted fields",
                "details": details,
            }
        }
        return JSONResponse(body, status_code=422)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "database": engine.dialect.name}

    @app.get("/api/catalogue")
    def get_catalogue() -> dict:
        return catalogue.as_dict()

    @app.post("/api/price")
    def post_price(design: Design) -> dict:
        return price(design)

    @app.post("/api/quotes", status_code=201)
    def post_quote(body: QuoteCreate) -> dict:
        return quotes.create_quote(engine, body.design, body.customer.name, body.customer.email)

    @app.get("/api/quotes/{ref}")
    def get_quote(ref: str) -> dict:
        return quotes.get_quote(engine, ref.upper())

    @app.put("/api/quotes/{ref}")
    def put_quote(
        ref: str, body: QuoteRevise, if_match: Annotated[str, Header(alias="If-Match")]
    ) -> dict:
        try:
            expected = int(if_match.strip('"W/ '))
        except ValueError as exc:
            raise AppError("If-Match must be the revision number you edited") from exc
        return quotes.revise_quote(engine, ref.upper(), expected, body.design, body.note)

    @app.post("/api/quotes/{ref}/booking")
    def post_booking(
        ref: str,
        body: BookingRequest,
        idempotency_key: Annotated[
            str, Header(alias="Idempotency-Key", min_length=8, max_length=64)
        ],
    ) -> JSONResponse:
        result = quotes.book_week(
            engine, settings, ref.upper(), body.week_start, idempotency_key, today()
        )
        return JSONResponse(result, status_code=200 if result["replayed"] else 201)

    @app.get("/api/workshop/weeks")
    def get_weeks(
        count: Annotated[int, Query(ge=1, le=26)] = 12,
        hours_tenths: Annotated[int, Query(ge=0, le=2000)] = 0,
    ) -> dict:
        return workshop.weeks_report(engine, settings, today(), count, hours_tenths)

    @app.get("/api/workshop/quotes")
    def get_recent(
        status: Literal["draft", "booked"] = "draft",
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> list[dict]:
        return quotes.recent_quotes(engine, status, limit)

    return app

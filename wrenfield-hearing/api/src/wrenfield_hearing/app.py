"""HTTP API. Every error leaves as {"error": {"code", "message", "details"}}."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.engine import Engine

from . import __version__, clinic
from .booking import Desk, Person, Slot
from .config import Settings
from .db import make_engine, migrate
from .errors import ClinicError

log = logging.getLogger("wrenfield")

# The code travels in a header, so it stays out of addresses, histories and logs.
Code = Annotated[str, Header(alias="X-Visit-Code", max_length=16)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SlotIn(Body):
    day: date
    start: int = Field(ge=0, le=95)
    staff_id: int | None = None

    def slot(self) -> Slot:
        return Slot(self.day, self.start, self.staff_id)


class HoldIn(SlotIn):
    service: str = Field(max_length=20)
    follow_up: SlotIn | None = None


class DetailsIn(Body):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(max_length=254)
    phone: str = Field(max_length=30)

    @field_validator("email")
    @classmethod
    def looks_like_email(cls, value: str) -> str:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter an email address like name@example.com")
        return value

    @field_validator("phone")
    @classmethod
    def looks_like_phone(cls, value: str) -> str:
        digits = re.sub(r"[\s()+-]", "", value)
        if not digits.isdigit() or not 10 <= len(digits) <= 13:
            raise ValueError("Enter a phone number with 10 to 13 digits")
        return value


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    now: Callable[[], datetime] | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=settings.log_level, format="%(message)s")
    engine = engine or make_engine(settings.database_url)
    migrate(engine)
    desk = Desk(engine, settings, now or (lambda: datetime.now(UTC)))

    app = FastAPI(title="Wrenfield Hearing API", version=__version__)
    app.state.desk = desk

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        started = time.perf_counter()
        request_id = uuid.uuid4().hex[:12]
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["Cache-Control"] = "no-store"
        route = request.scope.get("route")
        # The route's pattern, not the address: a visit's reference has no place in a log.
        entry = {
            "id": request_id,
            "method": request.method,
            "route": getattr(route, "path", "unknown"),
            "status": response.status_code,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }
        log.info(json.dumps(entry))
        return response

    @app.exception_handler(ClinicError)
    async def clinic_error(_request: Request, exc: ClinicError) -> JSONResponse:
        return JSONResponse(exc.as_dict(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": str(e["loc"][-1]),
                "message": e["msg"].removeprefix("Value error, "),
            }
            for e in exc.errors()
        ]
        message = "Please check the details below."
        body = {"error": {"code": "invalid_request", "message": message, "details": details}}
        return JSONResponse(body, status_code=422)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "database": engine.dialect.name}

    @app.get("/api/clinic")
    def get_clinic() -> dict:
        return clinic.as_dict()

    @app.get("/api/availability")
    def get_availability(
        service: str,
        first: Annotated[date, Query(alias="from")],
        days: Annotated[int, Query(ge=1, le=35)] = 14,
        staff_id: int | None = None,
    ) -> list[dict]:
        return desk.availability(service, first, days, staff_id)

    @app.post("/api/visits", status_code=201)
    def post_visit(
        body: HoldIn,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=64)],
    ) -> JSONResponse:
        follow = body.follow_up.slot() if body.follow_up else None
        visit, repeat = desk.hold(body.service, body.slot(), idempotency_key, follow)
        return JSONResponse(visit, status_code=200 if repeat else 201)

    @app.get("/api/visits/{ref}")
    def get_visit(ref: str, code: Code) -> dict:
        return desk.get(ref, code)

    @app.put("/api/visits/{ref}/details")
    def put_details(ref: str, body: DetailsIn, code: Code) -> dict:
        return desk.confirm(ref, code, Person(body.name, body.email, body.phone))

    @app.put("/api/visits/{ref}/time")
    def put_time(ref: str, body: SlotIn, code: Code) -> dict:
        return desk.move(ref, code, body.slot())

    @app.delete("/api/visits/{ref}")
    def delete_visit(ref: str, code: Code) -> dict:
        return desk.cancel(ref, code)

    return app

"""HTTP API for Steepside Cargo Co-op. OpenAPI docs are served at /docs."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine

from . import dispatch, jobs, slots, stats
from .config import Settings
from .db import make_engine, migrate, riders
from .errors import CourierError, NotFound, Unauthorised
from .network import network_dict
from .observability import Metrics, configure_logging, request_logger
from .pricing import TARIFF, quote
from .security import LoginThrottle, issue_token, read_token, verify_pin

Size = Literal["envelope", "parcel", "crate", "bulky"]
Speed = Literal["scheduled", "same_day", "express"]


class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pickup: str = Field(min_length=2, max_length=20)
    dropoff: str = Field(min_length=2, max_length=20)
    size: Size
    kg: int = Field(ge=1, le=120)
    speed: Speed = "scheduled"


class BookingIn(QuoteIn):
    slot_id: int | None = None
    sender_name: str = Field(min_length=2, max_length=80)
    recipient_name: str = Field(min_length=2, max_length=80)
    notes: str = Field(default="", max_length=240)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rider_id: int
    pin: str = Field(pattern=r"^\d{4}$")


class AdvanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to: Literal["picked_up", "delivered", "booked"]


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    if engine is None:
        engine = make_engine(settings.database_url)
        migrate(engine)
    throttle = LoginThrottle(settings.max_login_failures, settings.login_lockout)
    metrics = Metrics()

    app = FastAPI(
        title="Steepside Cargo Co-op API",
        version="1.0.0",
        description="Quotes, slots, bookings, rider dispatch and tracking for an invented "
        "cargo-bike courier co-operative in the invented city of Kelderby.",
    )
    app.middleware("http")(request_logger(metrics))

    @app.exception_handler(CourierError)
    async def courier_error(_request: Request, exc: CourierError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status, content={"error": exc.code, "message": exc.message}
        )

    def current_rider(authorization: Annotated[str | None, Header()] = None) -> int:
        if not authorization or not authorization.startswith("Bearer "):
            raise Unauthorised("sign in on the riders' page first")
        return read_token(settings.secret, authorization.removeprefix("Bearer "), settings.now())

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        with engine.connect() as conn:
            conn.execute(select(1))
        return {"status": "ok", "database": engine.dialect.name}

    @app.get("/api/metrics")
    def get_metrics() -> dict[str, Any]:
        return metrics.snapshot()

    @app.get("/api/network")
    def network() -> dict[str, Any]:
        return {"network": network_dict(), "tariff": TARIFF}

    @app.post("/api/quotes")
    def make_quote(body: QuoteIn) -> dict[str, Any]:
        return quote(body.pickup, body.dropoff, body.size, body.kg, body.speed).to_dict()

    @app.get("/api/slots")
    def get_slots(
        day: Annotated[date, Query(alias="date")],
        load: Annotated[Size, Query(alias="size")] = "parcel",
    ) -> dict[str, Any]:
        bike = TARIFF["sizes"][load]["bike"]
        with engine.begin() as conn:
            rows = slots.list_slots(conn, settings, day, bike)
        return {"date": day.isoformat(), "bike": slots.bike_class(bike), "slots": rows}

    @app.post("/api/jobs", status_code=201)
    def create_job(
        body: BookingIn,
        idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
    ) -> Any:
        if not idempotency_key:
            raise CourierError("send an Idempotency-Key header so retries are safe")
        req = jobs.BookingRequest(**body.model_dump())
        job, created = jobs.book(engine, settings, req, idempotency_key)
        return job if created else JSONResponse(job, status_code=200)

    @app.get("/api/jobs/{code}")
    def get_job(code: str) -> dict[str, Any]:
        return jobs.track(engine, code)

    @app.post("/api/jobs/{code}/cancel")
    def cancel_job(code: str) -> dict[str, Any]:
        return jobs.cancel(engine, settings, code)

    @app.get("/api/riders")
    def list_riders() -> list[dict[str, Any]]:
        with engine.connect() as conn:
            rows = conn.execute(
                select(riders.c.id, riders.c.name, riders.c.bike)
                .where(riders.c.active == 1)
                .order_by(riders.c.name)
            ).all()
        return [{"id": r.id, "name": r.name, "bike": r.bike} for r in rows]

    @app.post("/api/riders/login")
    def login(body: LoginIn) -> dict[str, Any]:
        now = settings.now()
        if throttle.locked(body.rider_id, now):
            return JSONResponse(  # type: ignore[return-value]
                status_code=429,
                content={"error": "locked", "message": "too many wrong PINs; wait ten minutes"},
            )
        with engine.connect() as conn:
            row = conn.execute(select(riders).where(riders.c.id == body.rider_id)).first()
        if row is None or not row.active or not verify_pin(body.pin, row.pin_salt, row.pin_hash):
            throttle.record_failure(body.rider_id, now)
            raise Unauthorised("that rider and PIN do not match")
        throttle.reset(body.rider_id)
        token = issue_token(settings.secret, row.id, now, settings.token_ttl)
        return {"token": token, "rider": {"id": row.id, "name": row.name, "bike": row.bike}}

    @app.get("/api/board")
    def get_board(rider_id: int = Depends(current_rider)) -> dict[str, Any]:
        return dispatch.board(engine, settings, rider_id)

    @app.post("/api/board/claim-next")
    def claim_next(rider_id: int = Depends(current_rider)) -> dict[str, Any]:
        job = dispatch.claim_next(engine, settings, rider_id)
        if job is None:
            raise NotFound("no open jobs you can carry right now")
        return job

    @app.post("/api/jobs/{code}/claim")
    def claim(code: str, rider_id: int = Depends(current_rider)) -> dict[str, Any]:
        return dispatch.claim(engine, settings, rider_id, code)

    @app.post("/api/jobs/{code}/advance")
    def advance(
        code: str, body: AdvanceIn, rider_id: int = Depends(current_rider)
    ) -> dict[str, Any]:
        return dispatch.advance(engine, settings, rider_id, code, body.to)

    @app.get("/api/stats")
    def get_stats() -> dict[str, Any]:
        return stats.co_op_stats(engine, settings)

    return app

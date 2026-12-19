"""FastAPI application: public pledge API plus a small staff API."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine

from . import domain, pledges, stats
from .config import Settings
from .db import make_engine, migrate
from .errors import AppError, Unauthorised
from .security import SlidingWindow, issue_token, pin_matches, read_token

log = logging.getLogger("brindlecombe.http")


class PledgeIn(BaseModel):
    premise_id: int
    plan: str = Field(min_length=3, max_length=16)
    name: str = Field(max_length=80)
    email: str = Field(max_length=254)
    consent: bool


class WithdrawIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class StaffLoginIn(BaseModel):
    pin: str = Field(min_length=4, max_length=12)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for key in ("request_id", "path", "status", "ms", "reference", "area", "build_month"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        return json.dumps(data)


def configure_logging(level: str) -> None:
    root = logging.getLogger("brindlecombe")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(level)


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    if engine is None:
        engine = make_engine(settings.database_url)
        migrate(engine)
    pledge_limit = SlidingWindow(settings.pledges_per_minute, 60.0)
    login_limit = SlidingWindow(5, 600.0)

    app = FastAPI(
        title="Brindlecombe Fibre pledge API",
        version="1.0.0",
        description="Street-by-street pledges for a community full-fibre build (invented).",
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        log.info(
            "request",
            extra={
                "request_id": request_id,
                "path": request.url.path,
                "status": response.status_code,
                "ms": ms,
            },
        )
        return response

    @app.exception_handler(AppError)
    async def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=exc.status)

    def client_key(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def staff(authorization: str | None = Header(default=None)) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise Unauthorised("Sign in as staff first.")
        return read_token(settings.secret, authorization[7:], datetime.now())

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "today": settings.clock().isoformat()}

    @app.get("/api/plans")
    def plans() -> dict:
        return {
            "plans": [
                {
                    "code": p.code,
                    "name": p.name,
                    "download_mbps": p.download_mbps,
                    "upload_mbps": p.upload_mbps,
                    "monthly_pence": p.monthly_pence,
                    "business_only": p.business_only,
                }
                for p in domain.PLANS
            ],
            "rules": {
                "take_up_threshold": domain.RULES.take_up_threshold,
                "funding_threshold": domain.RULES.funding_threshold,
                "months_counted": domain.RULES.months_counted,
                "gross_margin": domain.RULES.gross_margin,
                "rural_home_voucher_pence": domain.RULES.rural_home_voucher_pence,
                "rural_business_voucher_pence": domain.RULES.rural_business_voucher_pence,
            },
        }

    @app.get("/api/town")
    def town() -> dict:
        return stats.town_summary(engine)

    @app.get("/api/areas/{code}")
    def area(code: str) -> dict:
        return stats.area_detail(engine, code)

    @app.get("/api/premises")
    def premises(postcode: str = Query(min_length=5, max_length=10)) -> dict:
        return stats.lookup_postcode(engine, postcode)

    @app.get("/api/streets")
    def street_search(q: str = Query(max_length=40)) -> list[dict]:
        return stats.search_streets(engine, q)

    @app.get("/api/league")
    def league() -> list[dict]:
        return stats.league(engine)

    @app.get("/api/timeline")
    def timeline() -> dict:
        return stats.timeline(engine)

    @app.get("/api/schedule")
    def schedule() -> list[dict]:
        return stats.build_schedule(engine)

    @app.post("/api/pledges", status_code=201)
    def create(
        body: PledgeIn,
        request: Request,
        idempotency_key: str | None = Header(default=None),
    ) -> JSONResponse:
        pledge_limit.hit(client_key(request), "Too many pledges from this connection.")
        req = pledges.PledgeRequest(body.premise_id, body.plan, body.name, body.email, body.consent)
        status, payload = pledges.create_pledge(engine, settings, req, idempotency_key)
        return JSONResponse(payload, status_code=status)

    @app.post("/api/pledges/{reference}/withdraw")
    def withdraw(reference: str, body: WithdrawIn) -> dict:
        return pledges.withdraw_pledge(engine, settings, reference, body.code)

    @app.post("/api/staff/login")
    def staff_login(body: StaffLoginIn, request: Request) -> dict:
        key = client_key(request)
        if not pin_matches(body.pin, settings.staff_pin):
            login_limit.hit(key, "Too many wrong PINs.")
            raise Unauthorised("That PIN is not right.")
        login_limit.clear(key)
        token = issue_token(settings.secret, "staff", settings.token_ttl, datetime.now())
        return {"token": token, "expires_in": int(settings.token_ttl.total_seconds())}

    @app.get("/api/staff/pledges")
    def staff_pledges(
        _who: str = Depends(staff),
        area: str | None = None,
        status: str = "active",
        page: int = 1,
        page_size: int = 25,
    ) -> dict:
        return stats.staff_pledges(engine, area, status, page, page_size)

    @app.get("/api/staff/reconcile")
    def staff_reconcile(_who: str = Depends(staff)) -> dict:
        return stats.reconcile(engine)

    return app

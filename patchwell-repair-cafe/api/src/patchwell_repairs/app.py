"""HTTP layer: routes, the bench code, error envelopes and request logging."""

import logging
import time
import uuid
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from . import __version__
from .benches import Benches
from .catalogue import BY_ID, NOT_TODAY
from .config import DEMO_BENCH_TOKEN, DEMO_NOW, Clock, Settings
from .db import connect, migrate
from .errors import AppError, NotFound
from .ledger import Ledger
from .models import BookingIn, OutcomeIn
from .observability import configure, request_id
from .seed import seed

log = logging.getLogger(__name__)
SessionDate = Annotated[str, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")]


def _problem(status: int, code: str, message: str, details: list[dict] | None = None):
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": details or []}},
    )


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    settings = settings or Settings()
    configure(settings.log_level)
    clock = clock or Clock(DEMO_NOW if settings.in_memory else None)
    db = connect(settings)
    migrate(db)
    if settings.seed and db.slots.count_documents({}, limit=1) == 0:
        result = seed(db, clock.today(), demo_bookings=settings.in_memory)
        log.info("seeded", extra={"fields": result})
    benches = Benches(db, clock, DEMO_BENCH_TOKEN if settings.in_memory else settings.bench_token)
    ledger = Ledger(db)

    app = FastAPI(
        title="Patchwell Repair Café",
        version=__version__,
        description="Bench bookings, repair odds and a searchable ledger of fixes.",
    )
    app.state.db = db
    app.state.benches = benches

    @app.middleware("http")
    async def _log(request: Request, call_next):
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:12]
        token = request_id.set(rid)
        started = time.perf_counter()
        try:
            response: Response = await call_next(request)
            fields = {
                "method": request.method,
                # The route, not the address: tickets have their number in the path.
                "route": getattr(request.scope.get("route"), "path", "unmatched"),
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000, 1),
            }
            log.info("request", extra={"fields": fields})
        finally:
            request_id.reset(token)
        response.headers["x-request-id"] = rid
        return response

    @app.exception_handler(AppError)
    async def _app_error(_: Request, error: AppError):
        return _problem(error.status, error.code, error.message, error.details)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, error: RequestValidationError):
        details = [
            {
                "field": str(e["loc"][-1]) if len(e["loc"]) > 1 else "",
                "message": e["msg"].removeprefix("Value error, "),
            }
            for e in error.errors()
        ]
        return _problem(422, "invalid", "Some of that needs another look.", details)

    def volunteer(authorization: Annotated[str | None, Header()] = None) -> None:
        benches.check_volunteer(authorization)

    @app.get("/api/health")
    def health() -> dict:
        db.meta.find_one({"_id": "schema"})
        return {"status": "ok", "version": __version__}

    @app.get("/api/home")
    def home() -> dict:
        """Everything the front page needs, in one request."""
        return {
            "today": clock.today().isoformat(),
            "sessions": benches.sessions(),
            "totals": ledger.totals(),
            "latest": ledger.search(outcome="fixed")["entries"][:4],
            "not_today": [{"what": what, "why": why} for what, why in NOT_TODAY],
        }

    @app.get("/api/items")
    def items() -> dict:
        return {"items": ledger.items()}

    @app.get("/api/times")
    def times(session: SessionDate, item: str) -> dict:
        if item not in BY_ID:
            raise NotFound("We don't have a page for that item.")
        return {"session": session, "times": benches.times(session, BY_ID[item].skill)}

    @app.get("/api/ledger")
    def search(
        item: str | None = None,
        part: str | None = None,
        outcome: Literal["fixed", "advice", "beyond"] | None = None,
        q: Annotated[str | None, Query(max_length=60)] = None,
        page: Annotated[int, Query(ge=1, le=500)] = 1,
    ) -> dict:
        return ledger.search(item, part, outcome, q, page)

    @app.post("/api/bookings", status_code=201)
    def book(
        body: BookingIn,
        response: Response,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=80)],
    ) -> dict:
        ticket, repeated = benches.book(body, idempotency_key)
        if repeated:
            response.status_code = 200
        return ticket

    @app.get("/api/bookings/{ref}")
    def ticket(ref: str, x_ticket_code: Annotated[str, Header()] = "") -> dict:
        return benches.ticket(ref, x_ticket_code)

    @app.delete("/api/bookings/{ref}", status_code=204)
    def cancel(ref: str, x_ticket_code: Annotated[str, Header()] = "") -> Response:
        benches.cancel(ref, x_ticket_code)
        return Response(status_code=204)

    @app.get("/api/bench", dependencies=[Depends(volunteer)])
    def board(session: SessionDate) -> dict:
        return benches.board(session)

    @app.post("/api/bench/{slot_id}/start", dependencies=[Depends(volunteer)])
    def start(slot_id: str) -> dict:
        return benches.start(slot_id)

    @app.post("/api/bench/{slot_id}/finish", dependencies=[Depends(volunteer)])
    def finish(slot_id: str, body: OutcomeIn) -> dict:
        return benches.finish(slot_id, body)

    return app

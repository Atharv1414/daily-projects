"""HTTP layer: routes, auth dependencies, error envelopes and request logging."""

import logging
import time
import uuid
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from . import __version__
from .auth import reader_for
from .config import Clock, Settings
from .db import connect, migrate
from .desk import Desk
from .errors import AppError
from .models import DecisionIn, ReadIn, StatusIn, SubmissionIn
from .observability import configure, request_id
from .press import Press
from .reading import ReadingQueue
from .seed import seed

log = logging.getLogger(__name__)


def _problem(status: int, code: str, message: str, details: list[dict] | None = None):
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message, "details": details or []}},
    )


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    settings = settings or Settings()
    configure(settings.log_level)
    clock = clock or Clock(settings.fixed_now if settings.in_memory else None)
    db = connect(settings)
    migrate(db)
    if settings.seed and db.windows.count_documents({}) == 0:
        result = seed(db, today=clock.today())
        log.info("seeded", extra={"fields": result})

    press = Press(db, clock, settings)
    queue = ReadingQueue(db, clock, settings)
    desk = Desk(db, clock, settings)

    app = FastAPI(
        title="Saltmarsh Press submissions",
        version=__version__,
        description="Open submissions, a blind reading queue and reader calibration.",
    )
    app.state.db = db
    app.state.clock = clock

    @app.middleware("http")
    async def _log(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        token = request_id.set(rid)
        started = time.perf_counter()
        try:
            response: Response = await call_next(request)
        finally:
            request_id.reset(token)
        response.headers["x-request-id"] = rid
        log.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                    "request_id": rid,
                }
            },
        )
        return response

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return _problem(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError):
        details = []
        for e in exc.errors():
            field = ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "header"))
            message = str(e["msg"]).removeprefix("Value error, ")
            details.append({"field": field, "message": message})
        return _problem(422, "invalid", "Some answers need another look.", details)

    def reader(authorization: Annotated[str | None, Header()] = None) -> dict:
        return reader_for(db, authorization)

    def editor(authorization: Annotated[str | None, Header()] = None) -> dict:
        return reader_for(db, authorization, editor=True)

    Reader = Annotated[dict, Depends(reader)]
    Editor = Annotated[dict, Depends(editor)]

    # public -----------------------------------------------------------------------------
    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "version": __version__}

    @app.get("/api/stats")
    def stats() -> dict:
        return desk.stats()

    @app.get("/api/windows")
    def windows() -> list[dict]:
        return press.windows()

    @app.post("/api/submissions", status_code=201)
    def submit(
        body: SubmissionIn,
        response: Response,
        idempotency_key: Annotated[str | None, Header(max_length=80)] = None,
    ) -> dict:
        result, created = press.submit(body, idempotency_key)
        if not created:
            response.status_code = 200
        return result

    @app.post("/api/status")
    def status(body: StatusIn) -> dict:
        return press.status(body.ref, body.token)

    @app.post("/api/withdraw")
    def withdraw(body: StatusIn) -> dict:
        return press.withdraw(body.ref, body.token)

    # readers ----------------------------------------------------------------------------
    @app.get("/api/me")
    def me(person: Reader) -> dict:
        return {"id": person["_id"], "name": person["name"], "role": person["role"]}

    @app.get("/api/queue")
    def queue_state(person: Reader) -> dict:
        return {**queue.waiting(person), "current": queue.current(person)}

    @app.post("/api/queue/claim")
    def claim(person: Reader) -> dict:
        return {"manuscript": queue.claim(person)}

    @app.post("/api/queue/{ref}/release", status_code=204)
    def release(ref: str, person: Reader) -> Response:
        queue.release(person, ref)
        return Response(status_code=204)

    @app.post("/api/queue/{ref}/read", status_code=201)
    def read(ref: str, body: ReadIn, person: Reader) -> dict:
        return queue.submit_read(person, ref, body)

    # editors ----------------------------------------------------------------------------
    @app.get("/api/desk")
    def shortlist(
        person: Editor,
        genre: str | None = None,
        sort: str = "calibrated",
        page: Annotated[int, Query(ge=1)] = 1,
        per_page: Annotated[int, Query(ge=1, le=50)] = 10,
        recommended: bool = False,
    ) -> dict:
        return desk.shortlist(
            genre=genre, sort=sort, page=page, per_page=per_page, recommended_only=recommended
        )

    @app.post("/api/desk/{ref}/decision")
    def decide(ref: str, body: DecisionIn, person: Editor) -> dict:
        return desk.decide(person, ref, body)

    @app.get("/api/desk/calibration")
    def calibration_report(person: Editor) -> dict:
        return desk.calibration_report()

    return app

"""HTTP layer: routes, authentication and error format. No rules live here.

This module does not postpone annotations: FastAPI has to resolve the aliases inside create_app.
"""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .catalogue import Catalogue
from .config import Settings
from .db import connect, prepare
from .errors import LibraryError
from .lending import Lending
from .lineage import ancestry
from .members import member_for, require_librarian
from .models import GerminationIn, LoanIn, ReturnIn, ReviewIn
from .observability import add_request_logging, configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    db = connect(settings)
    prepare(db, settings)
    app = FastAPI(title="Haverseed Library API", version="1.0.0")
    app.state.db = db
    add_request_logging(app)

    def catalogue() -> Catalogue:
        return Catalogue(db, settings.current_date())

    def lending() -> Lending:
        return Lending(db, settings.current_date(), settings.packets_per_season)

    def member(authorization: Annotated[str | None, Header()] = None) -> dict:
        return member_for(db, authorization)

    def librarian(who: Annotated[dict, Depends(member)]) -> dict:
        return require_librarian(who)

    Shelf = Annotated[Catalogue, Depends(catalogue)]
    Desk = Annotated[Lending, Depends(lending)]
    Member = Annotated[dict, Depends(member)]

    @app.exception_handler(LibraryError)
    async def explain(_: Request, error: LibraryError) -> JSONResponse:
        body = {"code": error.code, "message": error.message, "details": error.details}
        return JSONResponse({"error": body}, status_code=error.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        details = [
            f"{'.'.join(str(p) for p in e['loc'] if p != 'body')}: {e['msg']}"
            for e in error.errors()
        ]
        body = {"code": "invalid", "message": "Please check the form.", "details": details}
        return JSONResponse({"error": body}, status_code=422)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "varieties": db.varieties.estimated_document_count()}

    @app.get("/api/stats")
    def stats(shelf: Shelf) -> dict:
        return shelf.stats()

    @app.get("/api/varieties")
    def varieties(shelf: Shelf) -> list[dict]:
        # A few dozen varieties: the website filters them itself, instantly and offline.
        return shelf.list()

    @app.get("/api/varieties/{slug}")
    def variety(slug: str, shelf: Shelf) -> dict:
        return shelf.get(slug)

    @app.get("/api/batches/{batch_id}/ancestry")
    def batch_ancestry(batch_id: str) -> list[dict]:
        return ancestry(db, batch_id)

    @app.get("/api/me")
    def me(who: Member, desk: Desk) -> dict:
        return {
            "name": who["name"],
            "garden": who["garden"],
            "role": who["role"],
            "allowance": desk.allowance(who["_id"]),
            "loans": desk.loans(who["_id"]),
        }

    @app.post("/api/loans", status_code=201)
    def borrow(
        request: LoanIn,
        who: Member,
        desk: Desk,
        response: Response,
        idempotency_key: Annotated[str | None, Header(max_length=80)] = None,
    ) -> dict:
        loan, created = desk.borrow(who, request, idempotency_key)
        if not created:
            response.status_code = 200
        return {"loan": loan, "allowance": desk.allowance(who["_id"])}

    @app.post("/api/loans/{loan_id}/returns", status_code=201)
    def bring_back(loan_id: str, request: ReturnIn, who: Member, desk: Desk) -> dict:
        return desk.bring_back(who, loan_id, request)

    @app.get("/api/desk/waiting", dependencies=[Depends(librarian)])
    def waiting(desk: Desk) -> list[dict]:
        return desk.waiting()

    @app.post("/api/batches/{batch_id}/tests", status_code=201, dependencies=[Depends(librarian)])
    def record_test(batch_id: str, request: GerminationIn, desk: Desk) -> dict:
        return desk.record_test(batch_id, request)

    @app.post("/api/batches/{batch_id}/review", dependencies=[Depends(librarian)])
    def review(batch_id: str, request: ReviewIn, desk: Desk) -> dict:
        return desk.review(batch_id, request.decision)

    return app

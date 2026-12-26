"""FastAPI application: routes, authentication and error handling."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import date
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from . import __version__, services
from .database import make_engine, make_session_factory
from .errors import DomainError
from .models import Employee, Status
from .schemas import (
    ApproveIn,
    BalanceOut,
    CloseYearIn,
    EmployeeCreated,
    EmployeeIn,
    EmployeeOut,
    LeaveRequestIn,
    LeaveRequestOut,
    RejectIn,
    TeamIn,
    TeamOut,
)
from .workdays import bank_holidays

Clock = Callable[[], date]


async def database_turn(request: Request) -> AsyncIterator[None]:
    """Let one request use the database at a time; the others queue here, on the event loop.

    SQLite would make them queue anyway, inside ``BEGIN IMMEDIATE``, but there each one holds a
    worker thread while it waits. A burst could then use up every thread, leaving none for the
    request that has the lock to finish on.
    """
    async with request.app.state.database_lock:
        yield


def get_session(
    request: Request, _turn: Annotated[None, Depends(database_turn, scope="function")]
) -> Iterator[Session]:
    """One transaction per request, committed before the response is sent (``scope="function"``),
    so a save that fails is reported as an error and never as a success."""
    session = request.app.state.sessions()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session, scope="function")]


def today(request: Request) -> date:
    return request.app.state.clock()


def current_user(session: SessionDep, x_api_key: Annotated[str | None, Header()] = None) -> Employee:
    if not x_api_key:
        raise HTTPException(401, "Send your key in the X-API-Key header.")
    employee = services.employee_by_key(session, x_api_key)
    if employee is None:
        raise HTTPException(401, "Unknown API key.")
    return employee


def require_hr(user: Annotated[Employee, Depends(current_user)]) -> Employee:
    if not services.is_hr(user):
        raise HTTPException(403, "HR only.")
    return user


UserDep = Annotated[Employee, Depends(current_user)]
HrDep = Annotated[Employee, Depends(require_hr)]
TodayDep = Annotated[date, Depends(today)]


def create_app(database_url: str = "sqlite:///leave.db", clock: Clock = date.today) -> FastAPI:
    app = FastAPI(
        title="Annual Leave Booking API",
        version=__version__,
        description="Book, approve and report annual leave under UK rules.",
    )
    engine = make_engine(database_url)
    app.state.engine = engine
    app.state.sessions = make_session_factory(engine)
    app.state.database_lock = asyncio.Lock()
    app.state.clock = clock

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.to_dict()})

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/bank-holidays/{year}", tags=["calendar"])
    def list_bank_holidays(year: int) -> list[dict[str, str]]:
        return [{"date": d.isoformat(), "name": name} for d, name in bank_holidays(year)]

    # ------------------------------------------------------------------ people

    @app.get("/me", response_model=EmployeeOut, tags=["people"])
    def me(user: UserDep) -> Employee:
        return user

    @app.get("/me/balance", response_model=BalanceOut, tags=["balances"])
    def my_balance(session: SessionDep, user: UserDep, now: TodayDep, year: int | None = None) -> dict:
        return services.compute_balance(session, user, year or now.year).as_dict()

    @app.get("/employees/{employee_id}/balance", response_model=BalanceOut, tags=["balances"])
    def employee_balance(
        employee_id: int, session: SessionDep, user: UserDep, now: TodayDep, year: int | None = None
    ) -> dict:
        employee = services.get_employee(session, employee_id)
        if not services.can_view(user, employee):
            raise HTTPException(403, "You can only see your own balance or your reports'.")
        return services.compute_balance(session, employee, year or now.year).as_dict()

    @app.post("/teams", response_model=TeamOut, status_code=201, tags=["people"])
    def create_team(body: TeamIn, session: SessionDep, _hr: HrDep):
        return services.create_team(session, body.name, body.min_cover)

    @app.post("/employees", response_model=EmployeeCreated, status_code=201, tags=["people"])
    def create_employee(body: EmployeeIn, session: SessionDep, _hr: HrDep) -> dict:
        employee = services.create_employee(session, **body.model_dump())
        key = services.issue_api_key(session, employee)
        return {**EmployeeOut.model_validate(employee).model_dump(), "api_key": key}

    @app.post("/employees/{employee_id}/api-key", status_code=201, tags=["people"])
    def replace_api_key(employee_id: int, session: SessionDep, hr: HrDep) -> dict:
        return {"employee_id": employee_id, "api_key": services.replace_api_key(session, hr, employee_id)}

    @app.get("/employees/{employee_id}/leaver-settlement", tags=["balances"])
    def leaver_settlement(employee_id: int, leaving_date: date, session: SessionDep, user: UserDep) -> dict:
        return services.leaver_settlement(session, user, employee_id, leaving_date)

    # ------------------------------------------------------------------ leave requests

    @app.post("/leave-requests", response_model=LeaveRequestOut, status_code=201, tags=["leave"])
    def submit(body: LeaveRequestIn, session: SessionDep, user: UserDep, now: TodayDep):
        return services.submit_request(
            session,
            user,
            start=body.start_date,
            end=body.end_date,
            start_half=body.start_half,
            end_half=body.end_half,
            note=body.note,
            employee_id=body.employee_id,
            today=now,
        )

    @app.get("/leave-requests", response_model=list[LeaveRequestOut], tags=["leave"])
    def list_requests(
        session: SessionDep,
        user: UserDep,
        status: Status | None = None,
        employee_id: int | None = None,
    ):
        return services.list_requests(session, user, status.value if status else None, employee_id)

    @app.get("/leave-requests/{request_id}", response_model=LeaveRequestOut, tags=["leave"])
    def get_request(request_id: int, session: SessionDep, user: UserDep):
        return services.get_request(session, user, request_id)

    @app.get("/leave-requests/{request_id}/cover-check", tags=["leave"])
    def cover_check(request_id: int, session: SessionDep, user: UserDep) -> dict:
        request = services.get_request(session, user, request_id)
        shortfalls = services.cover_shortfalls(session, request)
        return {"request_id": request.id, "ok": not shortfalls, "shortfalls": shortfalls}

    @app.post("/leave-requests/{request_id}/approve", response_model=LeaveRequestOut, tags=["leave"])
    def approve(request_id: int, session: SessionDep, user: UserDep, body: ApproveIn | None = None):
        body = body or ApproveIn()
        return services.approve_request(session, user, request_id, body.comment, body.override_cover)

    @app.post("/leave-requests/{request_id}/reject", response_model=LeaveRequestOut, tags=["leave"])
    def reject(request_id: int, body: RejectIn, session: SessionDep, user: UserDep):
        return services.reject_request(session, user, request_id, body.reason)

    @app.post("/leave-requests/{request_id}/cancel", response_model=LeaveRequestOut, tags=["leave"])
    def cancel(request_id: int, session: SessionDep, user: UserDep, now: TodayDep):
        return services.cancel_request(session, user, request_id, now)

    # ------------------------------------------------------------------ reports

    @app.get("/teams/{team_id}/calendar", tags=["reports"])
    def calendar(
        team_id: int,
        session: SessionDep,
        user: UserDep,
        start: Annotated[date, Query(alias="from")],
        end: Annotated[date, Query(alias="to")],
    ) -> dict:
        return services.team_calendar(session, user, team_id, start, end)

    @app.post("/leave-years/{year}/close", tags=["reports"])
    def close_year(year: int, session: SessionDep, hr: HrDep, body: CloseYearIn | None = None) -> dict:
        rows = services.close_year(session, hr, year, (body or CloseYearIn()).cap)
        return {
            "year": year,
            "people": len(rows),
            "carried_over": sum(r["carried_over"] for r in rows),
            "forfeited": sum(r["forfeited"] for r in rows),
            "rows": rows,
        }

    return app

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from leave_booking import services
from leave_booking.api import create_app
from leave_booking.database import make_engine, make_session_factory
from leave_booking.models import Employee, Role

TODAY = date(2027, 1, 4)  # a Monday


@pytest.fixture
def session() -> Iterator[Session]:
    engine = make_engine("sqlite://")
    with make_session_factory(engine)() as s:
        yield s
    engine.dispose()


class Org:
    """A small team: HR, a manager and four staff (one part-time), minimum cover 3."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.team = services.create_team(session, "Dispatch", 3)
        self.hr_team = services.create_team(session, "HR", 0)
        self.hr = self.add("Hana HR", role=Role.HR.value, team=self.hr_team.id)
        self.manager = self.add("Mo Manager", role=Role.MANAGER.value, manager=self.hr)
        self.staff = [self.add(f"Staff {i}", manager=self.manager) for i in range(3)]
        self.part_timer = self.add("Pat Parttime", manager=self.manager, working_pattern="MON,TUE,WED")

    def add(
        self,
        name: str,
        *,
        role: str = Role.EMPLOYEE.value,
        team: int | None = None,
        manager: Employee | None = None,
        **kw,
    ) -> Employee:
        kw.setdefault("start_date", date(2020, 1, 1))
        kw.setdefault("annual_salary", Decimal("26000"))
        return services.create_employee(
            self.session,
            name=name,
            email=name.lower().replace(" ", ".") + "@example.com",
            team_id=team or self.team.id,
            role=role,
            manager_id=manager.id if manager else None,
            **kw,
        )

    def book(self, who: Employee, start: date, end: date | None = None, **kw):
        return services.submit_request(self.session, who, start=start, end=end or start, today=TODAY, **kw)

    def book_and_approve(self, who: Employee, start: date, end: date | None = None, **kw):
        request = self.book(who, start, end, **kw)
        approver = who.manager if who.manager_id else self.hr
        return services.approve_request(self.session, approver, request.id)


@pytest.fixture
def org(session: Session) -> Org:
    return Org(session)


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app("sqlite://", clock=lambda: TODAY)
    with app.state.sessions.begin() as s:
        team = services.create_team(s, "People", 0)
        hr = services.create_employee(
            s,
            name="Hana HR",
            email="hana@example.com",
            team_id=team.id,
            role=Role.HR.value,
            start_date=date(2020, 1, 1),
        )
        app.state.hr_key = services.issue_api_key(s, hr)
    with TestClient(app) as c:
        c.hr = {"X-API-Key": app.state.hr_key}
        yield c
    app.state.engine.dispose()

"""Reporting and administration routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from .. import reports, services
from ..config import Settings
from ..models import User
from ..schemas import SlaReportOut, UserOut, WorkloadRow
from .deps import admin_user, get_now, get_session, get_settings, staff_user

router = APIRouter(tags=["reports & admin"])


class AgentIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    team: str
    role: str = Field(default="agent", pattern="^(agent|admin)$")


@router.get("/reports/sla", response_model=SlaReportOut)
def sla_report(
    start: datetime | None = None,
    end: datetime | None = None,
    _: User = Depends(staff_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> dict:
    """SLA compliance by priority for tickets raised between ``start`` and ``end`` (ISO 8601)."""
    return reports.sla_report(session, now, start, end)


@router.get("/reports/workload", response_model=list[WorkloadRow])
def workload(
    _: User = Depends(staff_user), session: Session = Depends(get_session), now: datetime = Depends(get_now)
) -> list[dict]:
    return reports.team_workload(session, now)


@router.post("/admin/agents", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_agent(
    body: AgentIn,
    _: User = Depends(admin_user),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> User:
    return services.register_user(
        session,
        email=body.email,
        name=body.name,
        password=body.password,
        role=body.role,
        team=body.team,
        now=now,
        iterations=settings.password_iterations,
    )


@router.post("/admin/auto-close")
def auto_close(
    _: User = Depends(admin_user), session: Session = Depends(get_session), now: datetime = Depends(get_now)
) -> dict:
    """Close tickets that have sat resolved for longer than the reopen window (run nightly)."""
    closed = services.auto_close(session, now)
    return {"closed": [t.reference for t in closed]}

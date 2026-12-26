"""Pydantic v2 request and response models."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .models import Role, Status


class LeaveRequestIn(BaseModel):
    start_date: date
    end_date: date
    start_half: bool = Field(False, description="First day is afternoon only")
    end_half: bool = Field(False, description="Last day is morning only")
    note: str | None = Field(None, max_length=500)
    employee_id: int | None = Field(None, description="HR only: book for someone else")


class LeaveRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    start_date: date
    end_date: date
    start_half: bool
    end_half: bool
    days: float
    status: Status
    note: str | None
    decision_comment: str | None
    decided_by_id: int | None
    cover_override: bool
    created_on: date


class ApproveIn(BaseModel):
    comment: str | None = Field(None, max_length=500)
    override_cover: bool = False


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class BalanceOut(BaseModel):
    employee_id: int
    year: int
    full_year_allowance: float
    allowance: float
    carried_over: float
    bank_holidays: int
    approved: float
    pending: float
    available: float
    statutory_minimum: float


class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    min_cover: int = Field(0, ge=0)


class TeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    min_cover: int


class EmployeeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    team_id: int
    start_date: date
    end_date: date | None = None
    role: Role = Role.EMPLOYEE
    manager_id: int | None = None
    working_pattern: str = "MON,TUE,WED,THU,FRI"
    contractual_days: float = Field(25.0, ge=0, le=60)
    annual_salary: Decimal = Field(Decimal("30000"), gt=0)


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: Role
    team_id: int
    manager_id: int | None
    working_pattern: str
    contractual_days: float
    start_date: date
    end_date: date | None


class EmployeeCreated(EmployeeOut):
    api_key: str = Field(description="Shown once. Only a hash is stored.")


class CloseYearIn(BaseModel):
    cap: float = Field(5.0, ge=0, le=20)

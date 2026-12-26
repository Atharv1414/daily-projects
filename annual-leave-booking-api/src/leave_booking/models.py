"""SQLAlchemy 2.0 ORM models.

Constraints that must never be broken (status values, date order, positive days, one
carry-over per person per year) are enforced by the database as well as the service layer.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .workdays import parse_pattern


class Base(DeclarativeBase):
    pass


class Role(str, Enum):
    EMPLOYEE = "employee"
    MANAGER = "manager"
    HR = "hr"


class Status(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = (CheckConstraint("min_cover >= 0", name="ck_team_min_cover"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    min_cover: Mapped[int] = mapped_column(default=0)

    members: Mapped[list[Employee]] = relationship(back_populates="team")


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint("role IN ('employee', 'manager', 'hr')", name="ck_employee_role"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_employee_dates"),
        CheckConstraint("contractual_days >= 0", name="ck_employee_contractual"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    role: Mapped[str] = mapped_column(String(20), default=Role.EMPLOYEE.value)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    working_pattern: Mapped[str] = mapped_column(String(40), default="MON,TUE,WED,THU,FRI")
    contractual_days: Mapped[float] = mapped_column(Float, default=25.0)
    annual_salary: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("30000"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)

    team: Mapped[Team] = relationship(back_populates="members")
    manager: Mapped[Employee | None] = relationship(remote_side=[id])

    @property
    def pattern(self) -> frozenset[int]:
        return parse_pattern(self.working_pattern)

    @property
    def days_per_week(self) -> int:
        return len(self.pattern)

    def employed_on(self, day: date) -> bool:
        return self.start_date <= day and (self.end_date is None or day <= self.end_date)


class ApiKey(Base):
    """API keys are stored as SHA-256 hashes; the plain key is shown once when issued."""

    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))

    employee: Mapped[Employee] = relationship()


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_dates"),
        CheckConstraint("days > 0", name="ck_leave_days_positive"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="ck_leave_status"),
        Index("ix_leave_employee_status", "employee_id", "status"),
        Index("ix_leave_dates", "start_date", "end_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    start_half: Mapped[bool] = mapped_column(default=False)
    end_half: Mapped[bool] = mapped_column(default=False)
    days: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default=Status.PENDING.value)
    note: Mapped[str | None] = mapped_column(String(500))
    decision_comment: Mapped[str | None] = mapped_column(String(500))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    cover_override: Mapped[bool] = mapped_column(default=False)
    created_on: Mapped[date] = mapped_column(Date)

    employee: Mapped[Employee] = relationship(foreign_keys=[employee_id])


class CarryOver(Base):
    """Days brought into ``year`` from the year before, written by the year-end close."""

    __tablename__ = "carry_overs"
    __table_args__ = (
        UniqueConstraint("employee_id", "year", name="uq_carry_over_employee_year"),
        CheckConstraint("days >= 0", name="ck_carry_over_days"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    year: Mapped[int]
    days: Mapped[float] = mapped_column(Float)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("leave_requests.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    action: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str | None] = mapped_column(String(500))
    at: Mapped[datetime] = mapped_column(DateTime)

"""Business logic. The API and the simulation both call these functions, so the rules live
in one place and are tested without HTTP."""

from __future__ import annotations

import hashlib
import secrets
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import entitlement as ent
from .errors import Conflict, DomainError, Forbidden, NotFound
from .models import ApiKey, AuditEvent, CarryOver, Employee, LeaveRequest, Role, Status, Team
from .workdays import (
    bank_holidays,
    bank_holidays_on_pattern,
    dates_between,
    format_pattern,
    is_bank_holiday,
    leave_days,
    parse_pattern,
    working_days,
)

MAX_CALENDAR_DAYS = 93
ACTIVE = (Status.PENDING.value, Status.APPROVED.value)


# --------------------------------------------------------------------------- keys and access


def hash_key(key: str) -> str:
    """Keys are 32 random bytes, so a fast hash is enough (no dictionary attack is possible)."""
    return hashlib.sha256(key.encode()).hexdigest()


def issue_api_key(session: Session, employee: Employee) -> str:
    key = "lv_" + secrets.token_urlsafe(32)
    session.add(ApiKey(key_hash=hash_key(key), employee_id=employee.id))
    session.flush()
    return key


def replace_api_key(session: Session, actor: Employee, employee_id: int) -> str:
    """A new key for someone who has lost theirs. The old one stops working."""
    if not is_hr(actor):
        raise Forbidden("forbidden", "Only HR can replace an API key.")
    employee = get_employee(session, employee_id)
    session.execute(delete(ApiKey).where(ApiKey.employee_id == employee.id))
    _audit(session, actor, "api_key_replaced", None, f"employee {employee.id}")
    return issue_api_key(session, employee)


def employee_by_key(session: Session, key: str) -> Employee | None:
    row = session.scalar(select(ApiKey).where(ApiKey.key_hash == hash_key(key)))
    return row.employee if row else None


def is_hr(actor: Employee) -> bool:
    return actor.role == Role.HR.value


def can_view(actor: Employee, employee: Employee) -> bool:
    return actor.id == employee.id or is_hr(actor) or employee.manager_id == actor.id


def can_decide(actor: Employee, employee: Employee) -> bool:
    """Line managers and HR decide; nobody approves their own leave."""
    return actor.id != employee.id and (is_hr(actor) or employee.manager_id == actor.id)


def _audit(session: Session, actor: Employee, action: str, request: LeaveRequest | None, detail: str = ""):
    session.add(
        AuditEvent(
            request_id=request.id if request else None,
            actor_id=actor.id,
            action=action,
            detail=detail or None,
            at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
    )


def get_employee(session: Session, employee_id: int) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None:
        raise NotFound("employee_not_found", f"Employee {employee_id} does not exist.")
    return employee


def get_request(session: Session, actor: Employee, request_id: int) -> LeaveRequest:
    """A request ``actor`` may see. Anyone else's gives the same error as one that does not exist,
    so trying numbers does not reveal who has booked leave."""
    request = session.get(LeaveRequest, request_id)
    if request is None or not can_view(actor, request.employee):
        raise NotFound("request_not_found", f"Leave request {request_id} does not exist.")
    return request


# --------------------------------------------------------------------------- set-up


def create_team(session: Session, name: str, min_cover: int) -> Team:
    if session.scalar(select(Team).where(Team.name == name)):
        raise Conflict("duplicate_team", f"A team called {name!r} already exists.")
    team = Team(name=name, min_cover=min_cover)
    session.add(team)
    session.flush()
    return team


def create_employee(
    session: Session,
    *,
    name: str,
    email: str,
    team_id: int,
    start_date: date,
    role: str = Role.EMPLOYEE.value,
    manager_id: int | None = None,
    working_pattern: str = "MON,TUE,WED,THU,FRI",
    contractual_days: float = 25.0,
    annual_salary: Decimal = Decimal("30000"),
    end_date: date | None = None,
) -> Employee:
    pattern = parse_pattern(working_pattern)
    # England and Wales have eight bank holidays in a normal year.
    ent.check_statutory(contractual_days, 8, len(pattern))
    if session.get(Team, team_id) is None:
        raise NotFound("team_not_found", f"Team {team_id} does not exist.")
    if manager_id is not None:
        get_employee(session, manager_id)
    if session.scalar(select(Employee).where(Employee.email == email.lower())):
        raise Conflict("duplicate_email", f"{email} is already registered.")
    if end_date is not None and end_date < start_date:
        raise DomainError("invalid_dates", "The end date is before the start date.")
    employee = Employee(
        name=name,
        email=email.lower(),
        team_id=team_id,
        role=role,
        manager_id=manager_id,
        working_pattern=format_pattern(pattern),
        contractual_days=contractual_days,
        annual_salary=annual_salary,
        start_date=start_date,
        end_date=end_date,
    )
    session.add(employee)
    session.flush()
    return employee


# --------------------------------------------------------------------------- balances


@dataclass
class Balance:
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

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def days_within(request: LeaveRequest, pattern: frozenset[int], lo: date, hi: date) -> float:
    """Days of ``request`` that fall inside ``[lo, hi]`` (half-day flags only at its real ends)."""
    start, end = max(request.start_date, lo), min(request.end_date, hi)
    if end < start:
        return 0.0
    try:
        return leave_days(
            start,
            end,
            pattern,
            request.start_half and start == request.start_date,
            request.end_half and end == request.end_date,
        )
    except DomainError:
        return 0.0


def _carry_over_row(session: Session, employee: Employee, year: int) -> CarryOver | None:
    """Days brought into ``year``. The row exists once the year before has been closed."""
    return session.scalar(
        select(CarryOver).where(CarryOver.employee_id == employee.id, CarryOver.year == year)
    )


def _carried_into(session: Session, employee: Employee, year: int) -> float:
    row = _carry_over_row(session, employee, year)
    return row.days if row else 0.0


def _requests_in_year(session: Session, employee: Employee, year: int, statuses: tuple[str, ...]):
    return session.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status.in_(statuses),
            LeaveRequest.start_date >= date(year, 1, 1),
            LeaveRequest.start_date <= date(year, 12, 31),
        )
    ).all()


def compute_balance(session: Session, employee: Employee, year: int) -> Balance:
    pattern = employee.pattern
    full = ent.full_year_allowance(employee.contractual_days, len(bank_holidays(year)), len(pattern))
    fraction = ent.service_fraction(year, employee.start_date, employee.end_date)
    allowance = ent.pro_rata_allowance(full, fraction)
    bh = 0
    if fraction > 0:
        first = max(date(year, 1, 1), employee.start_date)
        last = min(date(year, 12, 31), employee.end_date or date(year, 12, 31))
        bh = bank_holidays_on_pattern(first, last, pattern)
    requests = _requests_in_year(session, employee, year, ACTIVE)
    approved = sum(r.days for r in requests if r.status == Status.APPROVED.value)
    pending = sum(r.days for r in requests if r.status == Status.PENDING.value)
    carried = _carried_into(session, employee, year)
    return Balance(
        employee_id=employee.id,
        year=year,
        full_year_allowance=full,
        allowance=allowance,
        carried_over=carried,
        bank_holidays=bh,
        approved=approved,
        pending=pending,
        available=allowance + carried - bh - approved - pending,
        statutory_minimum=ent.statutory_minimum(len(pattern)),
    )


# --------------------------------------------------------------------------- requests


def submit_request(
    session: Session,
    actor: Employee,
    *,
    start: date,
    end: date,
    today: date,
    start_half: bool = False,
    end_half: bool = False,
    note: str | None = None,
    employee_id: int | None = None,
) -> LeaveRequest:
    """Book leave for yourself (HR may book for anyone, including in the past)."""
    employee = actor
    if employee_id is not None and employee_id != actor.id:
        if not is_hr(actor):
            raise Forbidden("forbidden", "Only HR can book leave for someone else.")
        employee = get_employee(session, employee_id)
    if start < today and not is_hr(actor):
        raise DomainError("dates_in_past", "Leave cannot start in the past. Ask HR to record it.")
    if not (employee.employed_on(start) and employee.employed_on(end)):
        raise DomainError("outside_employment", "The dates fall outside the person's employment.")

    days = leave_days(start, end, employee.pattern, start_half, end_half)

    clash = session.scalar(
        select(LeaveRequest).where(
            LeaveRequest.employee_id == employee.id,
            LeaveRequest.status.in_(ACTIVE),
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
    )
    if clash is not None:
        raise Conflict(
            "overlapping_request",
            f"These dates overlap request {clash.id} ({clash.start_date} to {clash.end_date}).",
            request_id=clash.id,
        )

    balance = compute_balance(session, employee, start.year)
    if days > balance.available:
        raise DomainError(
            "insufficient_balance",
            f"This request needs {days} days but only {balance.available} are available.",
            requested=days,
            available=balance.available,
        )

    request = LeaveRequest(
        employee_id=employee.id,
        start_date=start,
        end_date=end,
        start_half=start_half,
        end_half=end_half,
        days=days,
        status=Status.PENDING.value,
        note=note,
        created_on=today,
    )
    session.add(request)
    session.flush()
    _audit(session, actor, "submitted", request, f"{days} days")
    return request


def cover_shortfalls(session: Session, request: LeaveRequest) -> list[dict[str, object]]:
    """Days on which approving ``request`` would leave the team below its minimum cover.

    Anyone with approved leave on a day, even half a day, counts as away: being short in the
    afternoon is still being short.
    """
    employee = request.employee
    team = employee.team
    if team.min_cover <= 0:
        return []
    away = _absences(session, team, request.start_date, request.end_date, exclude=request.id)
    shortfalls = []
    for day in working_days(request.start_date, request.end_date, employee.pattern):
        present = [
            m
            for m in team.members
            if m.employed_on(day) and day.weekday() in m.pattern and m.id not in away[day]
        ]
        remaining = sum(1 for m in present if m.id != employee.id)
        if remaining < team.min_cover:
            shortfalls.append({"date": day.isoformat(), "remaining": remaining, "min_cover": team.min_cover})
    return shortfalls


def _absences(
    session: Session, team: Team, start: date, end: date, exclude: int | None = None
) -> dict[date, set[int]]:
    ids = [m.id for m in team.members]
    rows = session.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee_id.in_(ids),
            LeaveRequest.status == Status.APPROVED.value,
            LeaveRequest.start_date <= end,
            LeaveRequest.end_date >= start,
        )
    ).all()
    away: dict[date, set[int]] = defaultdict(set)
    for row in rows:
        if row.id == exclude:
            continue
        for day in dates_between(max(row.start_date, start), min(row.end_date, end)):
            away[day].add(row.employee_id)
    return away


def _pending_for_decision(session: Session, actor: Employee, request_id: int) -> LeaveRequest:
    request = get_request(session, actor, request_id)
    if not can_decide(actor, request.employee):
        raise Forbidden("forbidden", "Only the person's line manager or HR can decide this request.")
    if request.status != Status.PENDING.value:
        raise Conflict("invalid_transition", f"The request is already {request.status}.")
    return request


def approve_request(
    session: Session,
    actor: Employee,
    request_id: int,
    comment: str | None = None,
    override_cover: bool = False,
) -> LeaveRequest:
    request = _pending_for_decision(session, actor, request_id)
    shortfalls = cover_shortfalls(session, request)
    if shortfalls:
        if not override_cover:
            raise Conflict(
                "below_minimum_cover",
                f"Approving would leave {request.employee.team.name} below minimum cover "
                f"on {len(shortfalls)} day(s).",
                shortfalls=shortfalls,
            )
        if not is_hr(actor):
            raise Forbidden("override_not_allowed", "Only HR can approve below minimum cover.")
        if not comment:
            raise DomainError("comment_required", "Say why cover can be overridden.")
    taken_back = _take_back_carry_over(session, request.employee, request.start_date.year, request.days)
    request.cover_override = bool(shortfalls)
    request.status = Status.APPROVED.value
    request.decided_by_id = actor.id
    request.decision_comment = comment
    _audit(
        session, actor, "approved" + ("_with_override" if request.cover_override else ""), request, comment
    )
    if taken_back:
        _audit(session, actor, "carry_over_reduced", request, f"{taken_back} days")
    return request


def reject_request(session: Session, actor: Employee, request_id: int, reason: str) -> LeaveRequest:
    request = _pending_for_decision(session, actor, request_id)
    request.status = Status.REJECTED.value
    request.decided_by_id = actor.id
    request.decision_comment = reason
    _audit(session, actor, "rejected", request, reason)
    return request


def cancel_request(session: Session, actor: Employee, request_id: int, today: date) -> LeaveRequest:
    """Staff can withdraw pending leave, or approved leave that has not started; HR can cancel any."""
    request = get_request(session, actor, request_id)
    owner = request.employee_id == actor.id
    if not (owner or is_hr(actor)):
        raise Forbidden("forbidden", "Only the person or HR can cancel this request.")
    if request.status not in ACTIVE:
        raise Conflict("invalid_transition", f"The request is already {request.status}.")
    if request.status == Status.APPROVED.value and request.start_date <= today and not is_hr(actor):
        raise Conflict("already_started", "This leave has started. Ask HR to change it.")
    request.status = Status.CANCELLED.value
    _audit(session, actor, "cancelled", request)
    return request


def list_requests(
    session: Session, actor: Employee, status: str | None = None, employee_id: int | None = None
) -> list[LeaveRequest]:
    query = select(LeaveRequest).order_by(LeaveRequest.start_date, LeaveRequest.id)
    if status:
        query = query.where(LeaveRequest.status == status)
    if employee_id is not None:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if not is_hr(actor):
        reports = select(Employee.id).where(Employee.manager_id == actor.id)
        query = query.where((LeaveRequest.employee_id == actor.id) | LeaveRequest.employee_id.in_(reports))
    return list(session.scalars(query).all())


# --------------------------------------------------------------------------- team calendar


def team_calendar(session: Session, actor: Employee, team_id: int, start: date, end: date) -> dict:
    team = session.get(Team, team_id)
    if team is None:
        raise NotFound("team_not_found", f"Team {team_id} does not exist.")
    manages = any(m.manager_id == actor.id for m in team.members)
    if not (is_hr(actor) or actor.team_id == team_id or manages):
        raise Forbidden("forbidden", "You can only see calendars for teams you belong to or manage.")
    if end < start:
        raise DomainError("invalid_dates", "The end date is before the start date.")
    if (end - start).days + 1 > MAX_CALENDAR_DAYS:
        raise DomainError("range_too_long", f"Ask for at most {MAX_CALENDAR_DAYS} days at a time.")
    away = _absences(session, team, start, end)
    names = {m.id: m.name for m in team.members}
    days = []
    for day in dates_between(start, end):
        holiday = is_bank_holiday(day)
        scheduled = [
            m.id for m in team.members if not holiday and m.employed_on(day) and day.weekday() in m.pattern
        ]
        off = sorted(names[i] for i in scheduled if i in away[day])
        present = len(scheduled) - len(off)
        days.append(
            {
                "date": day.isoformat(),
                "bank_holiday": holiday,
                "scheduled": len(scheduled),
                "on_leave": off,
                "present": present,
                "below_cover": bool(scheduled) and present < team.min_cover,
            }
        )
    return {"team_id": team.id, "team": team.name, "min_cover": team.min_cover, "days": days}


# --------------------------------------------------------------------------- year end and leavers


def close_year(
    session: Session, actor: Employee, year: int, cap: float = ent.DEFAULT_CARRY_OVER_CAP
) -> list[dict[str, object]]:
    """Carry unused leave into ``year + 1`` (capped). Safe to run again: it overwrites.

    Requests still pending count as unused. If one is approved later, ``approve_request`` takes its
    days back out of the carry-over.
    """
    if not is_hr(actor):
        raise Forbidden("forbidden", "Only HR can close a leave year.")
    results = []
    next_start = date(year + 1, 1, 1)
    for employee in session.scalars(select(Employee).order_by(Employee.id)).all():
        if ent.service_fraction(year, employee.start_date, employee.end_date) == 0:
            continue
        if employee.end_date is not None and employee.end_date < next_start:
            continue
        balance = compute_balance(session, employee, year)
        unused = balance.available + balance.pending
        carried = ent.carry_forward(unused, cap)
        row = _carry_over_row(session, employee, year + 1)
        if row is None:
            session.add(CarryOver(employee_id=employee.id, year=year + 1, days=carried))
        else:
            row.days = carried
        results.append(
            {
                "employee_id": employee.id,
                "name": employee.name,
                "unused": unused,
                "carried_over": carried,
                "forfeited": max(0.0, unused - carried),
            }
        )
    _audit(session, actor, "year_closed", None, f"{year} -> {year + 1}, cap {cap}")
    session.flush()
    return results


def _take_back_carry_over(session: Session, employee: Employee, year: int, days: float) -> float:
    """Make room for ``days`` more leave in ``year`` if that year has already been closed.

    Days that would be forfeited are used first. After that they come out of what was carried into
    the next year, so no day is counted twice. Returns how many were taken back; refuses if they
    have been booked in the next year already.
    """
    row = _carry_over_row(session, employee, year + 1)
    if row is None:
        return 0.0
    balance = compute_balance(session, employee, year)
    still_unused = max(0.0, balance.available + balance.pending - days)
    excess = row.days - still_unused
    if excess <= 0:
        return 0.0
    if compute_balance(session, employee, year + 1).available < excess:
        raise Conflict(
            "carry_over_already_used",
            f"{excess} of these days were carried into {year + 1} and have been booked there since.",
            carried_days_needed=excess,
        )
    _take_back_carry_over(session, employee, year + 1, excess)  # that year may be closed as well
    row.days -= excess
    return excess


def leaver_settlement(session: Session, actor: Employee, employee_id: int, leaving_date: date) -> dict:
    """Holiday accrued to the leaving date against holiday taken, and what that is worth in pay.

    Positive days are paid in the final pay packet; negative days are leave taken in advance,
    which the employer may recover only if the contract allows it.
    """
    employee = get_employee(session, employee_id)
    if not (is_hr(actor) or employee.manager_id == actor.id):
        raise Forbidden("forbidden", "Only HR or the line manager can see a leaver settlement.")
    if leaving_date < employee.start_date:
        raise DomainError("invalid_dates", "The leaving date is before the start date.")
    year = leaving_date.year
    pattern = employee.pattern
    full = ent.full_year_allowance(employee.contractual_days, len(bank_holidays(year)), len(pattern))
    accrued = ent.pro_rata_allowance(full, ent.service_fraction(year, employee.start_date, leaving_date))
    carried = _carried_into(session, employee, year)
    first = max(date(year, 1, 1), employee.start_date)
    bh_taken = bank_holidays_on_pattern(first, leaving_date, pattern)
    approved = _requests_in_year(session, employee, year, (Status.APPROVED.value,))
    taken = sum(days_within(r, pattern, first, leaving_date) for r in approved)
    after = leaving_date + timedelta(days=1)
    booked_after = sum(days_within(r, pattern, after, date(year, 12, 31)) for r in approved)
    owed = accrued + carried - bh_taken - taken
    rate = ent.daily_rate(Decimal(employee.annual_salary), len(pattern))
    return {
        "employee_id": employee.id,
        "leaving_date": leaving_date.isoformat(),
        "accrued": accrued,
        "carried_over": carried,
        "bank_holidays_taken": bh_taken,
        "leave_taken": taken,
        "booked_after_leaving": booked_after,
        "balance_days": owed,
        "daily_rate": str(ent.to_pence(rate)),
        "amount": str(ent.to_pence(rate * Decimal(str(owed)))),
        "outcome": "pay_in_lieu" if owed > 0 else ("recover" if owed < 0 else "settled"),
    }

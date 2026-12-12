"""Priority matrix, SLA targets and SLA status calculations.

Priority follows the ITIL impact x urgency matrix. Each priority has a first-response and a resolution
target measured on a working-time calendar: P1 is worked 24x7, everything else in business hours. Time
spent waiting on the customer ("pending_customer") stops the resolution clock, and the paused minutes
are recorded per calendar so a later priority change still produces the right due date.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from .business_hours import AlwaysOpenCalendar, BusinessCalendar, Calendar

if TYPE_CHECKING:
    from .models import Ticket

Level = Literal["high", "medium", "low"]
Priority = Literal["P1", "P2", "P3", "P4"]

PRIORITY_MATRIX: dict[tuple[str, str], str] = {
    ("high", "high"): "P1",
    ("high", "medium"): "P2",
    ("high", "low"): "P3",
    ("medium", "high"): "P2",
    ("medium", "medium"): "P3",
    ("medium", "low"): "P4",
    ("low", "high"): "P3",
    ("low", "medium"): "P4",
    ("low", "low"): "P4",
}

BUSINESS = BusinessCalendar()
ALWAYS_OPEN = AlwaysOpenCalendar()

#: Share of the resolution target left below which a ticket is flagged "at_risk".
AT_RISK_THRESHOLD = 0.25


@dataclass(frozen=True)
class SlaTarget:
    """Response and resolution targets in calendar minutes."""

    response_minutes: int
    resolution_minutes: int
    calendar: Calendar

    def describe(self) -> str:
        return f"{self.response_minutes / 60:g}h / {self.resolution_minutes / 60:g}h {self.calendar.name}"


DAY = BUSINESS.minutes_per_day  # 510 minutes

SLA_TARGETS: dict[str, SlaTarget] = {
    "P1": SlaTarget(response_minutes=15, resolution_minutes=4 * 60, calendar=ALWAYS_OPEN),
    "P2": SlaTarget(response_minutes=60, resolution_minutes=8 * 60, calendar=BUSINESS),
    "P3": SlaTarget(response_minutes=4 * 60, resolution_minutes=3 * DAY, calendar=BUSINESS),
    "P4": SlaTarget(response_minutes=DAY, resolution_minutes=5 * DAY, calendar=BUSINESS),
}


def priority_for(impact: str, urgency: str) -> str:
    """Look up the priority for an impact and urgency pair."""
    try:
        return PRIORITY_MATRIX[(impact, urgency)]
    except KeyError as exc:
        raise ValueError(f"unknown impact/urgency pair: {impact}/{urgency}") from exc


def target_for(priority: str) -> SlaTarget:
    return SLA_TARGETS[priority]


def paused_minutes_for(ticket: Ticket, calendar: Calendar) -> float:
    """Minutes paused so far, measured on ``calendar`` (closed pauses only)."""
    return ticket.paused_clock_minutes if calendar.name == "24x7" else ticket.paused_business_minutes


def due_dates(created_at: datetime, priority: str, paused_minutes: float = 0.0) -> tuple[datetime, datetime]:
    """Response and resolution due times for a ticket of ``priority`` raised at ``created_at``."""
    target = target_for(priority)
    response_due = target.calendar.add_minutes(created_at, target.response_minutes)
    resolution_due = target.calendar.add_minutes(created_at, target.resolution_minutes + paused_minutes)
    return response_due, resolution_due


def refresh_due_dates(ticket: Ticket) -> None:
    """Recalculate a ticket's stored due dates from its priority and paused time."""
    calendar = target_for(ticket.priority).calendar
    ticket.response_due_at, ticket.resolution_due_at = due_dates(
        ticket.created_at, ticket.priority, paused_minutes_for(ticket, calendar)
    )


def response_status(ticket: Ticket, now: datetime) -> str:
    """``met``, ``breached`` or ``pending`` for the first-response target."""
    if ticket.first_response_at is not None:
        return "met" if ticket.first_response_at <= ticket.response_due_at else "breached"
    return "breached" if now > ticket.response_due_at else "pending"


def resolution_remaining_minutes(ticket: Ticket, now: datetime) -> float | None:
    """Working minutes left before the resolution target; negative when overdue, ``None`` when stopped."""
    if ticket.resolved_at is not None or ticket.paused_at is not None:
        return None
    calendar = target_for(ticket.priority).calendar
    if now <= ticket.resolution_due_at:
        return calendar.minutes_between(now, ticket.resolution_due_at)
    return -calendar.minutes_between(ticket.resolution_due_at, now)


def resolution_status(ticket: Ticket, now: datetime) -> str:
    """``met``, ``breached``, ``paused``, ``at_risk`` or ``on_track`` for the resolution target."""
    if ticket.resolved_at is not None:
        return "met" if ticket.resolved_at <= ticket.resolution_due_at else "breached"
    if ticket.paused_at is not None:
        # The clock is stopped, but a ticket that was already late stays late.
        return "breached" if ticket.paused_at > ticket.resolution_due_at else "paused"
    remaining = resolution_remaining_minutes(ticket, now)
    assert remaining is not None
    if remaining < 0:
        return "breached"
    if remaining < AT_RISK_THRESHOLD * target_for(ticket.priority).resolution_minutes:
        return "at_risk"
    return "on_track"


def is_breached(ticket: Ticket, now: datetime) -> bool:
    return response_status(ticket, now) == "breached" or resolution_status(ticket, now) == "breached"

"""SLA compliance and workload reporting for service-desk managers."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import sla
from .models import Ticket, User
from .workflow import ACTIVE_STATUSES


def _pct(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 1) if denominator else None


def _working_hours_to_resolve(ticket: Ticket) -> float:
    """Working time from raised to resolved on the priority's calendar, excluding time paused."""
    calendar = sla.target_for(ticket.priority).calendar
    elapsed = calendar.minutes_between(ticket.created_at, ticket.resolved_at)
    return (elapsed - sla.paused_minutes_for(ticket, calendar)) / 60


def sla_report(
    session: Session, now: datetime, start: datetime | None = None, end: datetime | None = None
) -> dict:
    """Response and resolution compliance per priority for tickets raised in ``[start, end)``.

    A target counts as *met* or *breached* once its outcome is known; tickets still inside their window
    are left out of the percentage so that young tickets do not flatter the figure.
    """
    query = select(Ticket)
    if start is not None:
        query = query.where(Ticket.created_at >= start)
    if end is not None:
        query = query.where(Ticket.created_at < end)
    tickets = list(session.scalars(query))

    groups: dict[str, list[Ticket]] = defaultdict(list)
    for ticket in tickets:
        groups[ticket.priority].append(ticket)

    def summarise(label: str, items: list[Ticket]) -> dict:
        response = [sla.response_status(t, now) for t in items]
        resolution = [sla.resolution_status(t, now) for t in items]
        resolved = [t for t in items if t.resolved_at is not None]
        hours = [_working_hours_to_resolve(t) for t in resolved]
        return {
            "priority": label,
            "target": sla.target_for(label).describe() if label in sla.SLA_TARGETS else "",
            "tickets": len(items),
            "response_met_pct": _pct(
                response.count("met"), response.count("met") + response.count("breached")
            ),
            "resolution_met_pct": _pct(
                resolution.count("met"), resolution.count("met") + resolution.count("breached")
            ),
            "median_hours_to_resolve": round(median(hours), 1) if hours else None,
            "open_breached": sum(1 for t in items if t.status in ACTIVE_STATUSES and sla.is_breached(t, now)),
            "reopened": sum(1 for t in items if t.reopened_count),
        }

    rows = [summarise(p, groups[p]) for p in sorted(groups)]
    return {"generated_at": now, "rows": rows, "overall": summarise("All", tickets)}


def team_workload(session: Session, now: datetime) -> list[dict]:
    """Open work per team: queue size, waiting on customer, breached and load per agent."""
    agents: dict[str, int] = defaultdict(int)
    for agent in session.scalars(select(User).where(User.role == "agent", User.is_active.is_(True))):
        agents[agent.team or "unassigned"] += 1
    active = list(session.scalars(select(Ticket).where(Ticket.status.in_(ACTIVE_STATUSES))))
    rows = []
    for team in sorted(set(agents) | {t.team for t in active}):
        items = [t for t in active if t.team == team]
        rows.append(
            {
                "team": team,
                "agents": agents.get(team, 0),
                "open": sum(1 for t in items if t.status in ("new", "open")),
                "pending_customer": sum(1 for t in items if t.status == "pending_customer"),
                "breached": sum(1 for t in items if sla.is_breached(t, now)),
                "at_risk": sum(1 for t in items if sla.resolution_status(t, now) == "at_risk"),
                "per_agent": round(len(items) / agents[team], 1) if agents.get(team) else None,
            }
        )
    return rows

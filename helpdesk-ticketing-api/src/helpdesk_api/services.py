"""Business rules. Routers call these; these call the ORM. Every function takes ``now`` explicitly."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import sla
from .errors import Conflict, Forbidden, NotAuthenticated, NotFound, PreconditionFailed
from .models import Comment, Ticket, TicketEvent, User
from .security import hash_password, verify_password
from .workflow import ACTIVE_STATUSES, REOPEN_WINDOW_BUSINESS_DAYS, can_transition, requester_may

#: Which support team owns each ticket category.
CATEGORY_TEAMS: dict[str, str] = {
    "hardware": "desktop",
    "software": "applications",
    "access": "identity",
    "network": "network",
}
TEAMS = tuple(sorted(set(CATEGORY_TEAMS.values())))


# --------------------------------------------------------------------------- users


def register_user(
    session: Session,
    *,
    email: str,
    name: str,
    password: str,
    now: datetime,
    role: str = "requester",
    team: str | None = None,
    iterations: int = 210_000,
    password_hash: str | None = None,
) -> User:
    """Create a user. Emails are unique and case-insensitive; agents must belong to a team."""
    email = email.strip().lower()
    if session.scalar(select(User).where(User.email == email)) is not None:
        raise Conflict("an account with this email already exists", code="email_taken")
    if role == "agent" and team not in TEAMS:
        raise Conflict(f"agents need a team, one of {', '.join(TEAMS)}", code="team_required")
    user = User(
        email=email,
        name=name.strip(),
        password_hash=password_hash or hash_password(password, iterations),
        role=role,
        team=team,
        created_at=now,
    )
    session.add(user)
    session.flush()
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise NotAuthenticated("incorrect email or password", code="invalid_credentials")
    return user


# --------------------------------------------------------------------------- helpers


def _record(session: Session, ticket: Ticket, actor: User | None, kind: str, now: datetime, **detail: Any):
    session.add(
        TicketEvent(
            ticket=ticket,
            actor_id=actor.id if actor else None,
            kind=kind,
            detail_json=json.dumps(detail, default=str, sort_keys=True),
            created_at=now,
        )
    )


def _touch(ticket: Ticket, now: datetime) -> None:
    ticket.updated_at = now


def check_version(ticket: Ticket, expected_version: int) -> None:
    """Reject the change if the client edited a stale copy (HTTP ``If-Match``)."""
    if ticket.version != expected_version:
        raise PreconditionFailed(
            f"ticket {ticket.reference} is at version {ticket.version}, not {expected_version}; "
            "fetch it again and reapply your change"
        )


def open_ticket_count(session: Session, agent_id: int) -> int:
    return session.scalar(
        select(func.count(Ticket.id)).where(
            Ticket.assignee_id == agent_id, Ticket.status.in_(ACTIVE_STATUSES)
        )
    )


def pick_agent(session: Session, team: str) -> User | None:
    """Least-loaded active agent in ``team``; ties go to the agent with the lowest id."""
    load = (
        select(Ticket.assignee_id, func.count(Ticket.id).label("n"))
        .where(Ticket.status.in_(ACTIVE_STATUSES), Ticket.assignee_id.is_not(None))
        .group_by(Ticket.assignee_id)
        .subquery()
    )
    query = (
        select(User)
        .outerjoin(load, load.c.assignee_id == User.id)
        .where(User.role == "agent", User.team == team, User.is_active.is_(True))
        .order_by(func.coalesce(load.c.n, 0), User.id)
        .limit(1)
    )
    return session.scalar(query)


def _pause(ticket: Ticket, now: datetime) -> None:
    if ticket.paused_at is None:
        ticket.paused_at = now


def _resume(ticket: Ticket, now: datetime) -> None:
    """Stop a pause, add its length to both pause counters and move the resolution due date."""
    if ticket.paused_at is None:
        return
    ticket.paused_business_minutes += sla.BUSINESS.minutes_between(ticket.paused_at, now)
    ticket.paused_clock_minutes += sla.ALWAYS_OPEN.minutes_between(ticket.paused_at, now)
    ticket.paused_at = None
    sla.refresh_due_dates(ticket)


# --------------------------------------------------------------------------- tickets


def create_ticket(
    session: Session,
    requester: User,
    *,
    subject: str,
    description: str,
    category: str,
    impact: str,
    urgency: str,
    now: datetime,
) -> Ticket:
    """Raise a ticket: set its priority and SLA due dates, and route it to the least-loaded agent."""
    priority = sla.priority_for(impact, urgency)
    response_due, resolution_due = sla.due_dates(now, priority)
    ticket = Ticket(
        subject=subject.strip(),
        description=description.strip(),
        category=category,
        impact=impact,
        urgency=urgency,
        priority=priority,
        team=CATEGORY_TEAMS[category],
        status="new",
        requester_id=requester.id,
        created_at=now,
        updated_at=now,
        response_due_at=response_due,
        resolution_due_at=resolution_due,
    )
    session.add(ticket)
    session.flush()
    _record(session, ticket, requester, "created", now, priority=priority, team=ticket.team)
    agent = pick_agent(session, ticket.team)
    if agent is not None:
        ticket.assignee_id = agent.id
        ticket.status = "open"
        _record(session, ticket, None, "assigned", now, assignee_id=agent.id, rule="least_loaded")
    session.flush()
    return ticket


def get_ticket(session: Session, user: User, ticket_id: int) -> Ticket:
    """Fetch a ticket the user may see. Requesters get 404, not 403, for other people's tickets."""
    ticket = session.get(Ticket, ticket_id)
    if ticket is None or (not user.is_staff and ticket.requester_id != user.id):
        raise NotFound(f"ticket {ticket_id} not found")
    return ticket


@dataclass
class TicketFilter:
    status: str | None = None
    priority: str | None = None
    team: str | None = None
    assignee_id: int | None = None
    unassigned: bool = False
    breached: bool | None = None
    q: str | None = None
    sort: str = "due"
    limit: int = 20
    offset: int = 0


def list_tickets(session: Session, user: User, flt: TicketFilter, now: datetime) -> tuple[list[Ticket], int]:
    """Filtered, sorted page of tickets plus the total match count."""
    query = select(Ticket)
    if not user.is_staff:
        query = query.where(Ticket.requester_id == user.id)
    if flt.status:
        query = query.where(Ticket.status == flt.status)
    if flt.priority:
        query = query.where(Ticket.priority == flt.priority)
    if flt.team:
        query = query.where(Ticket.team == flt.team)
    if flt.assignee_id is not None:
        query = query.where(Ticket.assignee_id == flt.assignee_id)
    if flt.unassigned:
        query = query.where(Ticket.assignee_id.is_(None))
    if flt.q:
        pattern = f"%{flt.q.lower()}%"
        query = query.where(
            or_(func.lower(Ticket.subject).like(pattern), func.lower(Ticket.description).like(pattern))
        )
    if flt.breached is not None:
        # Breach depends on the clock, the pause state and the resolution time together. SQL narrows the
        # candidates; the same Python rule used everywhere else makes the final call.
        candidates = list(session.scalars(query))
        matches = [t for t in candidates if sla.is_breached(t, now) == flt.breached]
        matches.sort(key=_sort_key(flt.sort))
        return matches[flt.offset : flt.offset + flt.limit], len(matches)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    if flt.sort == "due":
        query = query.order_by(Ticket.resolution_due_at, Ticket.id)
    else:
        query = query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
    items = list(session.scalars(query.offset(flt.offset).limit(flt.limit)))
    return items, total


def _sort_key(sort: str):
    if sort == "due":
        return lambda t: (t.resolution_due_at, t.id)
    return lambda t: (-t.created_at.timestamp(), -t.id)


def update_ticket(
    session: Session,
    actor: User,
    ticket: Ticket,
    *,
    expected_version: int,
    now: datetime,
    priority: str | None = None,
    assignee_id: int | None = None,
) -> Ticket:
    """Agent-only changes: re-prioritise (recomputes due dates) or reassign."""
    if not actor.is_staff:
        raise Forbidden("only agents can change priority or assignment")
    check_version(ticket, expected_version)
    if ticket.status == "closed":
        raise Conflict("closed tickets cannot be changed", code="ticket_closed")
    if priority is not None and priority != ticket.priority:
        old = ticket.priority
        ticket.priority = priority
        sla.refresh_due_dates(ticket)
        _record(session, ticket, actor, "priority_changed", now, old=old, new=priority)
    if assignee_id is not None and assignee_id != ticket.assignee_id:
        agent = session.get(User, assignee_id)
        if agent is None or agent.role != "agent" or not agent.is_active:
            raise Conflict(f"user {assignee_id} is not an active agent", code="invalid_assignee")
        old_assignee = ticket.assignee_id
        ticket.assignee_id = agent.id
        ticket.team = agent.team or ticket.team
        if ticket.status == "new":
            ticket.status = "open"
        _record(session, ticket, actor, "assigned", now, assignee_id=agent.id, previous=old_assignee)
    _touch(ticket, now)
    session.flush()
    return ticket


def transition(
    session: Session,
    actor: User,
    ticket: Ticket,
    *,
    target: str,
    expected_version: int,
    now: datetime,
    note: str | None = None,
) -> Ticket:
    """Move a ticket through the workflow, enforcing the state machine and who may do what."""
    check_version(ticket, expected_version)
    current = ticket.status
    if not can_transition(current, target):
        raise Conflict(f"cannot move a ticket from {current} to {target}", code="invalid_transition")
    if not actor.is_staff:
        if ticket.requester_id != actor.id or not requester_may(current, target):
            raise Forbidden("requesters can only reopen or close their own resolved tickets")
    if current == "new" and ticket.assignee_id is None:
        raise Conflict("assign the ticket before opening it", code="unassigned")

    if target == "pending_customer":
        _pause(ticket, now)
    elif target == "resolved":
        if not note:
            raise Conflict("a resolution note is required", code="resolution_note_required")
        _resume(ticket, now)
        ticket.resolved_at = now
        ticket.resolution_note = note
    elif target == "open":
        if current == "pending_customer":
            _resume(ticket, now)
        if current == "resolved":
            deadline = sla.BUSINESS.add_minutes(ticket.resolved_at, REOPEN_WINDOW_BUSINESS_DAYS * sla.DAY)
            if now > deadline:
                raise Conflict(
                    "the reopen window has passed; raise a new ticket instead", code="reopen_window_passed"
                )
            ticket.resolved_at = None
            ticket.reopened_count += 1
    elif target == "closed":
        ticket.closed_at = now

    ticket.status = target
    _touch(ticket, now)
    _record(session, ticket, actor, "status_changed", now, old=current, new=target, note=note)
    session.flush()
    return ticket


def add_comment(
    session: Session, actor: User, ticket: Ticket, *, body: str, internal: bool, now: datetime
) -> Comment:
    """Add a reply or internal note.

    * The first public reply from an agent stops the first-response clock.
    * A requester replying to a ticket that is waiting on them restarts the resolution clock.
    """
    if ticket.status == "closed":
        raise Conflict("closed tickets cannot take comments", code="ticket_closed")
    if internal and not actor.is_staff:
        raise Forbidden("only agents can write internal notes")
    comment = Comment(ticket=ticket, author_id=actor.id, body=body.strip(), internal=internal, created_at=now)
    session.add(comment)
    if actor.is_staff and not internal and ticket.first_response_at is None:
        ticket.first_response_at = now
        _record(session, ticket, actor, "first_response", now)
    if not actor.is_staff and ticket.status == "pending_customer":
        _resume(ticket, now)
        ticket.status = "open"
        _record(
            session,
            ticket,
            actor,
            "status_changed",
            now,
            old="pending_customer",
            new="open",
            note="customer replied",
        )
    _touch(ticket, now)
    session.flush()
    return comment


def visible_comments(ticket: Ticket, user: User) -> list[Comment]:
    return [c for c in ticket.comments if user.is_staff or not c.internal]


def auto_close(session: Session, now: datetime) -> list[Ticket]:
    """Close tickets resolved more than the reopen window ago. Returns the tickets closed."""
    closed = []
    for ticket in session.scalars(select(Ticket).where(Ticket.status == "resolved")):
        deadline = sla.BUSINESS.add_minutes(ticket.resolved_at, REOPEN_WINDOW_BUSINESS_DAYS * sla.DAY)
        if now > deadline:
            ticket.status = "closed"
            ticket.closed_at = now
            _touch(ticket, now)
            _record(
                session, ticket, None, "status_changed", now, old="resolved", new="closed", note="auto-close"
            )
            closed.append(ticket)
    session.flush()
    return closed

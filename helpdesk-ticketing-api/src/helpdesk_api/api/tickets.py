"""Ticket routes: raise, browse, update, move through the workflow, comment, audit."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from .. import services, sla
from ..models import Comment, Ticket, TicketEvent, User
from ..schemas import (
    CommentIn,
    CommentOut,
    EventOut,
    PriorityIn,
    StatusIn,
    TicketIn,
    TicketOut,
    TicketPage,
    TicketPatch,
    TransitionIn,
    UserRef,
)
from .deps import current_user, get_now, get_session, if_match_version, staff_user

router = APIRouter(prefix="/tickets", tags=["tickets"])


def to_out(ticket: Ticket, now: datetime) -> TicketOut:
    """Serialise a ticket together with its live SLA position."""
    return TicketOut(
        id=ticket.id,
        reference=ticket.reference,
        subject=ticket.subject,
        description=ticket.description,
        category=ticket.category,
        impact=ticket.impact,
        urgency=ticket.urgency,
        priority=ticket.priority,
        status=ticket.status,
        team=ticket.team,
        requester=UserRef.model_validate(ticket.requester),
        assignee=UserRef.model_validate(ticket.assignee) if ticket.assignee else None,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        first_response_at=ticket.first_response_at,
        resolved_at=ticket.resolved_at,
        closed_at=ticket.closed_at,
        reopened_count=ticket.reopened_count,
        resolution_note=ticket.resolution_note,
        sla={
            "response_due_at": ticket.response_due_at,
            "response_status": sla.response_status(ticket, now),
            "resolution_due_at": None if ticket.paused_at else ticket.resolution_due_at,
            "resolution_status": sla.resolution_status(ticket, now),
            "resolution_remaining_minutes": _round(sla.resolution_remaining_minutes(ticket, now)),
            "paused_minutes": round(
                sla.paused_minutes_for(ticket, sla.target_for(ticket.priority).calendar), 1
            ),
        },
        version=ticket.version,
    )


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 1)


def _with_etag(response: Response, ticket: Ticket) -> None:
    response.headers["ETag"] = f'"{ticket.version}"'


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create(
    body: TicketIn,
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> TicketOut:
    """Raise a ticket. Priority comes from impact x urgency; routing picks the least-loaded agent."""
    ticket = services.create_ticket(session, user, now=now, **body.model_dump())
    response.headers["Location"] = f"/tickets/{ticket.id}"
    _with_etag(response, ticket)
    return to_out(ticket, now)


@router.get("", response_model=TicketPage)
def browse(
    status_: StatusIn | None = Query(default=None, alias="status"),
    priority: PriorityIn | None = None,
    team: str | None = None,
    assignee: str | None = Query(default=None, description='an agent id, "me" or "none"'),
    breached: bool | None = None,
    q: str | None = Query(default=None, max_length=100),
    sort: str = Query(default="due", pattern="^(due|-created_at)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> TicketPage:
    """Worklist. Staff see every ticket, requesters only their own. Default order: soonest due first."""
    flt = services.TicketFilter(
        status=status_,
        priority=priority,
        team=team,
        breached=breached,
        q=q,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    if assignee == "me":
        flt.assignee_id = user.id
    elif assignee == "none":
        flt.unassigned = True
    elif assignee is not None and assignee.isdigit():
        flt.assignee_id = int(assignee)
    items, total = services.list_tickets(session, user, flt, now)
    return TicketPage(items=[to_out(t, now) for t in items], total=total, limit=limit, offset=offset)


@router.get("/{ticket_id}", response_model=TicketOut)
def read(
    ticket_id: int,
    response: Response,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> TicketOut:
    ticket = services.get_ticket(session, user, ticket_id)
    _with_etag(response, ticket)
    return to_out(ticket, now)


@router.patch("/{ticket_id}", response_model=TicketOut)
def patch(
    ticket_id: int,
    body: TicketPatch,
    response: Response,
    version: int = Depends(if_match_version),
    user: User = Depends(staff_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> TicketOut:
    """Re-prioritise or reassign. Needs ``If-Match`` so two agents cannot overwrite each other."""
    ticket = services.get_ticket(session, user, ticket_id)
    services.update_ticket(
        session,
        user,
        ticket,
        expected_version=version,
        now=now,
        priority=body.priority,
        assignee_id=body.assignee_id,
    )
    _with_etag(response, ticket)
    return to_out(ticket, now)


@router.post("/{ticket_id}/transitions", response_model=TicketOut)
def move(
    ticket_id: int,
    body: TransitionIn,
    response: Response,
    version: int = Depends(if_match_version),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> TicketOut:
    ticket = services.get_ticket(session, user, ticket_id)
    services.transition(
        session, user, ticket, target=body.to, note=body.note, expected_version=version, now=now
    )
    _with_etag(response, ticket)
    return to_out(ticket, now)


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def comment(
    ticket_id: int,
    body: CommentIn,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> Comment:
    ticket = services.get_ticket(session, user, ticket_id)
    return services.add_comment(session, user, ticket, body=body.body, internal=body.internal, now=now)


@router.get("/{ticket_id}/comments", response_model=list[CommentOut])
def comments(
    ticket_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)
) -> list[Comment]:
    """The conversation. Requesters never see internal notes."""
    return services.visible_comments(services.get_ticket(session, user, ticket_id), user)


@router.get("/{ticket_id}/events", response_model=list[EventOut])
def events(
    ticket_id: int, user: User = Depends(staff_user), session: Session = Depends(get_session)
) -> list[TicketEvent]:
    """Audit trail, staff only."""
    return services.get_ticket(session, user, ticket_id).events

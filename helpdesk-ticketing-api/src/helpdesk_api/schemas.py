"""Pydantic request and response models (the public API contract)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Category = Literal["hardware", "software", "access", "network"]
LevelIn = Literal["high", "medium", "low"]
PriorityIn = Literal["P1", "P2", "P3", "P4"]
StatusIn = Literal["new", "open", "pending_customer", "resolved", "closed"]


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    team: str | None


class UserRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class TicketIn(BaseModel):
    subject: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=1, max_length=10_000)
    category: Category
    impact: LevelIn = "low"
    urgency: LevelIn = "low"


class TicketPatch(BaseModel):
    priority: PriorityIn | None = None
    assignee_id: int | None = None


class TransitionIn(BaseModel):
    to: StatusIn
    note: str | None = Field(default=None, max_length=5_000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)
    internal: bool = False


class SlaOut(BaseModel):
    response_due_at: datetime
    response_status: str
    resolution_due_at: datetime | None
    resolution_status: str
    resolution_remaining_minutes: float | None
    paused_minutes: float


class TicketOut(BaseModel):
    id: int
    reference: str
    subject: str
    description: str
    category: str
    impact: str
    urgency: str
    priority: str
    status: str
    team: str
    requester: UserRef
    assignee: UserRef | None
    created_at: datetime
    updated_at: datetime
    first_response_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    reopened_count: int
    resolution_note: str | None
    sla: SlaOut
    version: int


class TicketPage(BaseModel):
    items: list[TicketOut]
    total: int
    limit: int
    offset: int


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author: UserRef
    body: str
    internal: bool
    created_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    actor_id: int | None
    detail: dict
    created_at: datetime


class SlaReportRow(BaseModel):
    priority: str
    target: str
    tickets: int
    response_met_pct: float | None
    resolution_met_pct: float | None
    median_hours_to_resolve: float | None
    open_breached: int
    reopened: int


class SlaReportOut(BaseModel):
    generated_at: datetime
    rows: list[SlaReportRow]
    overall: SlaReportRow


class WorkloadRow(BaseModel):
    team: str
    agents: int
    open: int
    pending_customer: int
    breached: int
    at_risk: int
    per_agent: float | None

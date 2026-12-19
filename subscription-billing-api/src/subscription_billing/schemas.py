"""Request and response bodies."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class PlanIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=80)
    amount_pence: int = Field(ge=0, le=10_000_000)
    interval: Literal["month", "year"]
    trial_days: int = Field(default=0, ge=0, le=90)


class PlanOut(PlanIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    active: bool


class CustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    country: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    payment_method: str = Field(min_length=3, max_length=60)


class CustomerPatch(BaseModel):
    payment_method: str = Field(min_length=3, max_length=60)


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    country: str
    payment_method: str
    credit_balance_pence: int
    created_on: date


class SubscriptionIn(BaseModel):
    customer_id: int
    plan_code: str


class PlanChangeIn(BaseModel):
    plan_code: str


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    customer_id: int
    plan_code: str
    status: str
    current_period_start: date
    current_period_end: date
    trial_end: date | None
    cancel_at_period_end: bool
    canceled_on: date | None
    cancel_reason: str | None

    @classmethod
    def of(cls, sub) -> SubscriptionOut:
        data = {name: getattr(sub, name) for name in cls.model_fields if name != "plan_code"}
        return cls.model_validate({**data, "plan_code": sub.plan.code})


class InvoiceLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    amount_pence: int


class InvoiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    number: str
    customer_id: int
    subscription_id: int
    reason: str
    status: str
    issue_date: date
    period_start: date
    period_end: date
    subtotal_pence: int
    credit_applied_pence: int
    vat_rate_bp: int
    vat_pence: int
    total_pence: int
    attempt_count: int
    next_attempt_date: date | None
    last_decline_code: str | None
    paid_date: date | None
    lines: list[InvoiceLineOut]


class PlanChangeOut(BaseModel):
    subscription: SubscriptionOut
    invoice: InvoiceOut | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str
    occurred_on: date
    payload: str
    signature: str


class BillingRunOut(BaseModel):
    as_of: date
    actions: dict[str, int]

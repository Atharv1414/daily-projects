"""ORM models. Money is stored as integer pence; dates are calendar dates (billing is day-granular)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

SUB_STATUSES = ("trialing", "active", "past_due", "canceled")
INVOICE_STATUSES = ("open", "paid", "uncollectible")


class Plan(Base):
    """A price point customers can subscribe to."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("amount_pence >= 0", name="ck_plan_amount"),
        CheckConstraint("interval IN ('month', 'year')", name="ck_plan_interval"),
        CheckConstraint("trial_days >= 0", name="ck_plan_trial"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    amount_pence: Mapped[int]
    interval: Mapped[str] = mapped_column(String(5))
    trial_days: Mapped[int] = mapped_column(default=0)
    active: Mapped[bool] = mapped_column(default=True)

    @property
    def monthly_pence(self) -> float:
        """Price normalised to one month, used for MRR."""
        return self.amount_pence / 12 if self.interval == "year" else float(self.amount_pence)


class Customer(Base):
    """A business that pays for a subscription."""

    __tablename__ = "customers"
    __table_args__ = (CheckConstraint("credit_balance_pence >= 0", name="ck_customer_credit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    country: Mapped[str] = mapped_column(String(2))
    payment_method: Mapped[str] = mapped_column(String(60))
    #: Net (ex-VAT) credit from downgrades, applied to the next invoice before VAT.
    credit_balance_pence: Mapped[int] = mapped_column(default=0)
    created_on: Mapped[date]

    subscriptions: Mapped[list[Subscription]] = relationship(back_populates="customer")


class Subscription(Base):
    """A customer's recurring subscription to one plan."""

    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(f"status IN {SUB_STATUSES}", name="ck_sub_status"),
        CheckConstraint("current_period_end > current_period_start", name="ck_sub_period"),
        # Backstop for the "one live subscription per customer" rule enforced in services.py.
        Index(
            "uq_one_live_subscription",
            "customer_id",
            unique=True,
            sqlite_where=text("status != 'canceled'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    plan_id: Mapped[int] = mapped_column(ForeignKey("plans.id"))
    status: Mapped[str] = mapped_column(String(10))
    anchor_day: Mapped[int]
    current_period_start: Mapped[date]
    current_period_end: Mapped[date]
    trial_end: Mapped[date | None]
    cancel_at_period_end: Mapped[bool] = mapped_column(default=False)
    canceled_on: Mapped[date | None]
    cancel_reason: Mapped[str | None] = mapped_column(String(30))
    created_on: Mapped[date]

    customer: Mapped[Customer] = relationship(back_populates="subscriptions")
    plan: Mapped[Plan] = relationship()
    invoices: Mapped[list[Invoice]] = relationship(back_populates="subscription")


class Invoice(Base):
    """A finalised bill, collected automatically from the customer's payment method."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(f"status IN {INVOICE_STATUSES}", name="ck_invoice_status"),
        CheckConstraint("total_pence = subtotal_pence - credit_applied_pence + vat_pence", name="ck_total"),
        # A billing period is invoiced at most once, however many times the billing run executes.
        Index(
            "uq_invoice_period",
            "subscription_id",
            "period_start",
            unique=True,
            sqlite_where=text("reason IN ('subscription_create', 'subscription_cycle')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    subscription_id: Mapped[int] = mapped_column(ForeignKey("subscriptions.id"))
    reason: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(15))
    issue_date: Mapped[date]
    period_start: Mapped[date]
    period_end: Mapped[date]
    subtotal_pence: Mapped[int]
    credit_applied_pence: Mapped[int] = mapped_column(default=0)
    vat_rate_bp: Mapped[int]
    vat_pence: Mapped[int]
    total_pence: Mapped[int]
    attempt_count: Mapped[int] = mapped_column(default=0)
    next_attempt_date: Mapped[date | None]
    last_decline_code: Mapped[str | None] = mapped_column(String(40))
    paid_date: Mapped[date | None]

    subscription: Mapped[Subscription] = relationship(back_populates="invoices")
    lines: Mapped[list[InvoiceLine]] = relationship(
        back_populates="invoice", cascade="all, delete-orphan", order_by="InvoiceLine.id"
    )


class InvoiceLine(Base):
    """One charge or credit on an invoice."""

    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    description: Mapped[str] = mapped_column(String(200))
    amount_pence: Mapped[int]

    invoice: Mapped[Invoice] = relationship(back_populates="lines")


class Event(Base):
    """An append-only webhook event, signed so receivers can verify it came from us."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(40), index=True)
    occurred_on: Mapped[date]
    payload: Mapped[str]
    signature: Mapped[str] = mapped_column(String(100), default="")


class IdempotencyRecord(Base):
    """Stored response for a request made with an ``Idempotency-Key`` header."""

    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int]
    response_body: Mapped[str]

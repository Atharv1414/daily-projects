"""Invoices, the billing run, webhook events and reporting."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from ..deps import get_billing, get_today, require_api_key
from ..errors import DomainError, NotFound
from ..models import Event, Invoice
from ..schemas import BillingRunOut, EventOut, InvoiceOut
from ..services import Billing, summary

router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut, tags=["invoices"])
def get_invoice(invoice_id: int, billing: Billing = Depends(get_billing)) -> Invoice:
    invoice = billing.session.get(Invoice, invoice_id)
    if invoice is None:
        raise NotFound("invoice", invoice_id)
    return invoice


@router.post("/invoices/{invoice_id}/pay", response_model=InvoiceOut, tags=["invoices"])
def pay_invoice(
    invoice_id: int, billing: Billing = Depends(get_billing), today: date = Depends(get_today)
) -> Invoice:
    """Try an open invoice again now, e.g. after the customer updates their card."""
    invoice = billing.pay_invoice_now(invoice_id, today)
    billing.session.commit()
    return invoice


@router.post("/billing/run", response_model=BillingRunOut, tags=["billing"])
def run_billing(
    as_of: date | None = None, billing: Billing = Depends(get_billing), today: date = Depends(get_today)
) -> BillingRunOut:
    """Renew due subscriptions, convert ended trials and retry failed payments up to ``as_of``."""
    as_of = as_of or today
    if as_of > today:
        raise DomainError("future_date", "cannot bill ahead of today", 422)
    actions = billing.run_billing(as_of)
    billing.session.commit()
    return BillingRunOut(as_of=as_of, actions=actions)


@router.get("/events", response_model=list[EventOut], tags=["webhooks"])
def list_events(
    type: str | None = None,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    billing: Billing = Depends(get_billing),
) -> list[Event]:
    """Signed events in order; poll with ``after_id`` to resume from the last one you processed."""
    query = select(Event).where(Event.id > after_id).order_by(Event.id).limit(limit)
    if type:
        query = query.where(Event.type == type)
    return list(billing.session.scalars(query))


@router.get("/reports/summary", tags=["reports"])
def report_summary(billing: Billing = Depends(get_billing)) -> dict:
    """MRR, ARR, subscriptions by status, cash collected, outstanding and written off."""
    return summary(billing.session)

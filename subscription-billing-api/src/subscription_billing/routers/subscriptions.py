"""Subscription lifecycle: create, change plan, cancel."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse

from ..deps import get_billing, get_today, idempotent, require_api_key
from ..schemas import InvoiceOut, PlanChangeIn, PlanChangeOut, SubscriptionIn, SubscriptionOut
from ..services import Billing

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"], dependencies=[Depends(require_api_key)])


@router.post("", status_code=201, response_model=SubscriptionOut)
def create_subscription(
    body: SubscriptionIn,
    billing: Billing = Depends(get_billing),
    today: date = Depends(get_today),
    idempotency_key: str | None = Header(default=None, max_length=100),
) -> JSONResponse:
    """Start a subscription. Send an ``Idempotency-Key`` so a retried request cannot bill twice."""

    def handler() -> tuple[int, SubscriptionOut]:
        sub = billing.create_subscription(body.customer_id, body.plan_code, today)
        return 201, SubscriptionOut.of(sub)

    return idempotent(billing.session, "create_subscription", idempotency_key, body.model_dump(), handler)


@router.get("/{sub_id}", response_model=SubscriptionOut)
def get_subscription(sub_id: int, billing: Billing = Depends(get_billing)) -> SubscriptionOut:
    return SubscriptionOut.of(billing._get_sub(sub_id))


@router.post("/{sub_id}/change-plan", response_model=PlanChangeOut)
def change_plan(
    sub_id: int,
    body: PlanChangeIn,
    billing: Billing = Depends(get_billing),
    today: date = Depends(get_today),
    idempotency_key: str | None = Header(default=None, max_length=100),
) -> JSONResponse:
    """Upgrade or downgrade with proration; returns the proration invoice for an upgrade."""

    def handler() -> tuple[int, PlanChangeOut]:
        sub, invoice = billing.change_plan(sub_id, body.plan_code, today)
        out = PlanChangeOut(
            subscription=SubscriptionOut.of(sub),
            invoice=InvoiceOut.model_validate(invoice) if invoice else None,
        )
        return 200, out

    return idempotent(billing.session, f"change_plan:{sub_id}", idempotency_key, body.model_dump(), handler)


@router.post("/{sub_id}/cancel", response_model=SubscriptionOut)
def cancel(
    sub_id: int,
    at_period_end: bool = True,
    billing: Billing = Depends(get_billing),
    today: date = Depends(get_today),
) -> SubscriptionOut:
    """Cancel at the end of the paid period (default) or immediately with ``?at_period_end=false``."""
    sub = billing.cancel_subscription(sub_id, today, at_period_end)
    billing.session.commit()
    return SubscriptionOut.of(sub)

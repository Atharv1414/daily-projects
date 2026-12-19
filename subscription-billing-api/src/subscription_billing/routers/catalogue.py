"""Plans and customers."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import select

from ..deps import get_billing, get_today, require_api_key
from ..errors import NotFound
from ..models import Customer, Invoice, Plan
from ..schemas import CustomerIn, CustomerOut, CustomerPatch, InvoiceOut, PlanIn, PlanOut
from ..services import Billing

router = APIRouter(dependencies=[Depends(require_api_key)])


@router.post("/plans", response_model=PlanOut, status_code=201, tags=["plans"])
def create_plan(body: PlanIn, billing: Billing = Depends(get_billing)) -> Plan:
    plan = billing.create_plan(**body.model_dump())
    billing.session.commit()
    return plan


@router.get("/plans", response_model=list[PlanOut], tags=["plans"])
def list_plans(billing: Billing = Depends(get_billing)) -> list[Plan]:
    return list(billing.session.scalars(select(Plan).order_by(Plan.amount_pence)))


@router.post("/customers", response_model=CustomerOut, status_code=201, tags=["customers"])
def create_customer(
    body: CustomerIn, billing: Billing = Depends(get_billing), today: date = Depends(get_today)
) -> Customer:
    customer = billing.create_customer(**body.model_dump(), today=today)
    billing.session.commit()
    return customer


def _customer(billing: Billing, customer_id: int) -> Customer:
    customer = billing.session.get(Customer, customer_id)
    if customer is None:
        raise NotFound("customer", customer_id)
    return customer


@router.get("/customers/{customer_id}", response_model=CustomerOut, tags=["customers"])
def get_customer(customer_id: int, billing: Billing = Depends(get_billing)) -> Customer:
    return _customer(billing, customer_id)


@router.patch("/customers/{customer_id}", response_model=CustomerOut, tags=["customers"])
def update_payment_method(
    customer_id: int, body: CustomerPatch, billing: Billing = Depends(get_billing)
) -> Customer:
    customer = _customer(billing, customer_id)
    customer.payment_method = body.payment_method
    billing.session.commit()
    return customer


@router.get("/customers/{customer_id}/invoices", response_model=list[InvoiceOut], tags=["customers"])
def customer_invoices(customer_id: int, billing: Billing = Depends(get_billing)) -> list[Invoice]:
    _customer(billing, customer_id)
    return list(
        billing.session.scalars(
            select(Invoice).where(Invoice.customer_id == customer_id).order_by(Invoice.id)
        )
    )

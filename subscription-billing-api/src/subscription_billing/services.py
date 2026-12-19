"""Billing rules. Routers and the simulation call these; nothing here knows about HTTP.

Functions flush but never commit: the caller owns the transaction, so a failed request leaves
no partial invoice behind.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import Settings
from .errors import DomainError, NotFound
from .gateway import PaymentGateway
from .models import Customer, Event, Invoice, InvoiceLine, Plan, Subscription
from .money import format_gbp, prorate, vat_on, vat_rate_for
from .periods import next_period_end
from .webhooks import sign

LIVE = ("trialing", "active", "past_due")


@dataclass
class Billing:
    """Everything a billing operation needs: the unit of work, the gateway and the settings."""

    session: Session
    gateway: PaymentGateway
    settings: Settings
    stats: Counter = field(default_factory=Counter)

    # ------------------------------------------------------------------ helpers

    def emit(self, type_: str, on: date, data: dict) -> Event:
        """Record a signed webhook event."""
        event = Event(type=type_, occurred_on=on, payload=json.dumps(data, sort_keys=True, default=str))
        self.session.add(event)
        self.session.flush()
        event.signature = sign(self.settings.webhook_secret, event.id, event.payload)
        return event

    def _invoice_number(self, issue_date: date) -> str:
        prefix = f"INV-{issue_date.year}-"
        count = self.session.scalar(select(func.count()).where(Invoice.number.like(f"{prefix}%")))
        return f"{prefix}{(count or 0) + 1:06d}"

    def _get_sub(self, sub_id: int) -> Subscription:
        sub = self.session.get(Subscription, sub_id)
        if sub is None:
            raise NotFound("subscription", sub_id)
        return sub

    def _get_plan(self, code: str) -> Plan:
        plan = self.session.scalar(select(Plan).where(Plan.code == code))
        if plan is None:
            raise NotFound("plan", code)
        if not plan.active:
            raise DomainError("plan_inactive", f"plan {code} is no longer sold")
        return plan

    # ------------------------------------------------------------------ catalogue

    def create_plan(
        self, code: str, name: str, amount_pence: int, interval: str, trial_days: int = 0
    ) -> Plan:
        """Add a plan; codes are unique."""
        if self.session.scalar(select(Plan).where(Plan.code == code)):
            raise DomainError("plan_exists", f"plan {code} already exists")
        plan = Plan(code=code, name=name, amount_pence=amount_pence, interval=interval, trial_days=trial_days)
        self.session.add(plan)
        self.session.flush()
        return plan

    def create_customer(
        self, name: str, email: str, country: str, payment_method: str, today: date
    ) -> Customer:
        """Add a customer; emails are unique, case-insensitively."""
        email = email.strip().lower()
        if self.session.scalar(select(Customer).where(Customer.email == email)):
            raise DomainError("customer_exists", f"a customer with email {email} already exists")
        customer = Customer(
            name=name, email=email, country=country.upper(), payment_method=payment_method, created_on=today
        )
        self.session.add(customer)
        self.session.flush()
        return customer

    # ------------------------------------------------------------------ invoicing

    def issue_invoice(
        self,
        sub: Subscription,
        reason: str,
        issue_date: date,
        period: tuple[date, date],
        lines: list[tuple[str, int]],
    ) -> Invoice:
        """Finalise an invoice: apply account credit, add VAT, then try to collect it straight away."""
        customer = sub.customer
        subtotal = sum(amount for _, amount in lines)
        credit = min(customer.credit_balance_pence, max(subtotal, 0))
        customer.credit_balance_pence -= credit
        rate = vat_rate_for(customer.country)
        vat = vat_on(subtotal - credit, rate)
        invoice = Invoice(
            number=self._invoice_number(issue_date),
            customer_id=customer.id,
            subscription=sub,
            reason=reason,
            status="open",
            issue_date=issue_date,
            period_start=period[0],
            period_end=period[1],
            subtotal_pence=subtotal,
            credit_applied_pence=credit,
            vat_rate_bp=rate,
            vat_pence=vat,
            total_pence=subtotal - credit + vat,
            attempt_count=0,
        )
        invoice.lines = [InvoiceLine(description=d, amount_pence=a) for d, a in lines]
        self.session.add(invoice)
        self.session.flush()
        self.stats["invoices_issued"] += 1
        self.emit(
            "invoice.created", issue_date, {"invoice": invoice.number, "total_pence": invoice.total_pence}
        )
        self.attempt_payment(invoice, issue_date)
        return invoice

    def _mark_paid(self, invoice: Invoice, on: date) -> None:
        invoice.status = "paid"
        invoice.paid_date = on
        invoice.next_attempt_date = None
        self.stats["payments_succeeded"] += 1
        if invoice.attempt_count > 1:
            self.stats["recovered_by_dunning"] += 1
        self.emit("invoice.paid", on, {"invoice": invoice.number, "total_pence": invoice.total_pence})
        sub = invoice.subscription
        if sub.status == "past_due" and not self._open_invoices(sub):
            sub.status = "active"

    def _open_invoices(self, sub: Subscription) -> list[Invoice]:
        return [inv for inv in sub.invoices if inv.status == "open"]

    def attempt_payment(self, invoice: Invoice, on: date) -> bool:
        """One automatic collection attempt. Failures schedule the next retry or end the subscription."""
        if invoice.total_pence == 0:
            self._mark_paid(invoice, on)
            return True
        invoice.attempt_count += 1
        result = self.gateway.charge(
            invoice.subscription.customer.payment_method,
            invoice.total_pence,
            invoice.number,
            invoice.attempt_count,
        )
        if result.succeeded:
            self._mark_paid(invoice, on)
            return True

        self.stats["payments_failed"] += 1
        invoice.last_decline_code = result.decline_code
        self.emit(
            "invoice.payment_failed",
            on,
            {
                "invoice": invoice.number,
                "attempt": invoice.attempt_count,
                "decline_code": result.decline_code,
            },
        )
        retries = self.settings.retry_days
        sub = invoice.subscription
        if invoice.attempt_count <= len(retries):
            invoice.next_attempt_date = on + timedelta(days=retries[invoice.attempt_count - 1])
            if sub.status in ("trialing", "active"):
                sub.status = "past_due"
        else:
            invoice.status = "uncollectible"
            invoice.next_attempt_date = None
            self.stats["written_off"] += 1
            self.emit(
                "invoice.uncollectible", on, {"invoice": invoice.number, "total_pence": invoice.total_pence}
            )
            if sub.status != "canceled":
                self._cancel(sub, on, "payment_failed")
        return False

    def pay_invoice_now(self, invoice_id: int, today: date) -> Invoice:
        """Customer-initiated retry, e.g. after updating their card. A failure leaves the schedule alone."""
        invoice = self.session.get(Invoice, invoice_id)
        if invoice is None:
            raise NotFound("invoice", invoice_id)
        if invoice.status != "open":
            raise DomainError("invoice_not_open", f"invoice {invoice.number} is {invoice.status}")
        result = self.gateway.charge(
            invoice.subscription.customer.payment_method,
            invoice.total_pence,
            invoice.number,
            invoice.attempt_count + 1,
        )
        if not result.succeeded:
            raise DomainError("payment_failed", f"payment declined: {result.decline_code}", 402)
        invoice.attempt_count += 1
        self._mark_paid(invoice, today)
        return invoice

    # ------------------------------------------------------------------ subscriptions

    def create_subscription(self, customer_id: int, plan_code: str, today: date) -> Subscription:
        """Start a subscription: a free trial if the plan has one, otherwise bill the first period now."""
        customer = self.session.get(Customer, customer_id)
        if customer is None:
            raise NotFound("customer", customer_id)
        plan = self._get_plan(plan_code)
        live = self.session.scalar(
            select(Subscription).where(Subscription.customer_id == customer_id, Subscription.status.in_(LIVE))
        )
        if live is not None:
            raise DomainError(
                "subscription_exists", f"customer {customer_id} already has subscription {live.id}"
            )

        if plan.trial_days:
            trial_end = today + timedelta(days=plan.trial_days)
            sub = Subscription(
                customer=customer,
                plan=plan,
                status="trialing",
                anchor_day=trial_end.day,
                current_period_start=today,
                current_period_end=trial_end,
                trial_end=trial_end,
                created_on=today,
            )
            self.session.add(sub)
            self.session.flush()
        else:
            end = next_period_end(today, plan.interval, today.day)
            sub = Subscription(
                customer=customer,
                plan=plan,
                status="active",
                anchor_day=today.day,
                current_period_start=today,
                current_period_end=end,
                created_on=today,
            )
            self.session.add(sub)
            self.session.flush()
            self.issue_invoice(
                sub, "subscription_create", today, (today, end), [self._period_line(plan, today, end)]
            )
        self.emit(
            "subscription.created", today, {"subscription": sub.id, "plan": plan.code, "status": sub.status}
        )
        return sub

    @staticmethod
    def _period_line(plan: Plan, start: date, end: date) -> tuple[str, int]:
        last = end - timedelta(days=1)
        return f"{plan.name} plan, {start:%d %b %Y} to {last:%d %b %Y}", plan.amount_pence

    def change_plan(self, sub_id: int, new_code: str, today: date) -> tuple[Subscription, Invoice | None]:
        """Switch plan mid-period with day-based proration.

        Unused days on the old plan become a credit and the remaining days on the new plan a charge.
        A positive net (upgrade) is invoiced now; a negative net (downgrade) goes to account credit.
        """
        sub = self._get_sub(sub_id)
        if sub.status == "canceled":
            raise DomainError("subscription_canceled", f"subscription {sub_id} is canceled")
        if sub.status == "past_due":
            raise DomainError("subscription_past_due", "settle the open invoice before changing plan")
        new = self._get_plan(new_code)
        old = sub.plan
        if new.id == old.id:
            raise DomainError("same_plan", f"subscription {sub_id} is already on {new_code}")
        if new.interval != old.interval:
            raise DomainError(
                "interval_mismatch", "switching between monthly and annual billing is not supported"
            )
        if not sub.current_period_start <= today < sub.current_period_end:
            raise DomainError("billing_run_required", "the current period has ended; run billing first")

        sub.plan = new
        invoice = None
        if sub.status == "trialing":
            net = 0
        else:
            period_days = (sub.current_period_end - sub.current_period_start).days
            remaining = (sub.current_period_end - today).days
            credit = -prorate(old.amount_pence, remaining, period_days)
            charge = prorate(new.amount_pence, remaining, period_days)
            net = credit + charge
            if net > 0:
                lines = [
                    (f"Unused time on {old.name} ({remaining} of {period_days} days)", credit),
                    (f"Remaining time on {new.name} ({remaining} of {period_days} days)", charge),
                ]
                invoice = self.issue_invoice(
                    sub, "subscription_update", today, (today, sub.current_period_end), lines
                )
            else:
                sub.customer.credit_balance_pence += -net
        self.emit(
            "subscription.updated",
            today,
            {"subscription": sub.id, "from": old.code, "to": new.code, "proration_pence": net},
        )
        return sub, invoice

    def cancel_subscription(self, sub_id: int, today: date, at_period_end: bool = True) -> Subscription:
        """Cancel now, or (the default) stop renewing at the end of the paid period."""
        sub = self._get_sub(sub_id)
        if sub.status == "canceled":
            raise DomainError("subscription_canceled", f"subscription {sub_id} is already canceled")
        if at_period_end:
            sub.cancel_at_period_end = True
            self.emit("subscription.updated", today, {"subscription": sub.id, "cancel_at_period_end": True})
        else:
            self._cancel(sub, today, "customer_request")
        return sub

    def _cancel(self, sub: Subscription, on: date, reason: str) -> None:
        sub.status = "canceled"
        sub.canceled_on = on
        sub.cancel_reason = reason
        sub.cancel_at_period_end = False
        # Stop automatic retries on anything still owed. The invoice stays open, so it is still
        # reported as outstanding and the customer can settle it with POST /invoices/{id}/pay.
        for invoice in self._open_invoices(sub):
            invoice.next_attempt_date = None
        self.stats[f"canceled_{reason}"] += 1
        self.emit("subscription.canceled", on, {"subscription": sub.id, "reason": reason})

    # ------------------------------------------------------------------ billing run

    def _roll_period(self, sub: Subscription) -> None:
        end = sub.current_period_end
        if sub.cancel_at_period_end:
            self._cancel(sub, end, "customer_request")
            return
        if sub.status == "trialing":
            sub.status = "active"
            self.stats["trials_converted"] += 1
        else:
            self.stats["renewals"] += 1
        new_end = next_period_end(end, sub.plan.interval, sub.anchor_day)
        sub.current_period_start, sub.current_period_end = end, new_end
        self.issue_invoice(
            sub, "subscription_cycle", end, (end, new_end), [self._period_line(sub.plan, end, new_end)]
        )

    def run_billing(self, as_of: date) -> dict[str, int]:
        """Process everything due up to ``as_of``, oldest first, and return what happened.

        Work is taken one date at a time (period ends, then payment retries), so a run that has
        missed several days catches up in the same order a daily run would have. Running it again
        for the same date finds nothing due and changes nothing.
        """
        before = Counter(self.stats)
        while True:
            next_end = self.session.scalar(
                select(func.min(Subscription.current_period_end)).where(
                    Subscription.status.in_(LIVE), Subscription.current_period_end <= as_of
                )
            )
            next_retry = self.session.scalar(
                select(func.min(Invoice.next_attempt_date)).where(
                    Invoice.status == "open", Invoice.next_attempt_date <= as_of
                )
            )
            due = min((d for d in (next_end, next_retry) if d is not None), default=None)
            if due is None:
                break
            subs = self.session.scalars(
                select(Subscription)
                .where(Subscription.status.in_(LIVE), Subscription.current_period_end == due)
                .order_by(Subscription.id)
            ).all()
            for sub in subs:
                self._roll_period(sub)
            invoices = self.session.scalars(
                select(Invoice)
                .where(Invoice.status == "open", Invoice.next_attempt_date == due)
                .order_by(Invoice.id)
            ).all()
            for invoice in invoices:
                self.stats["retries"] += 1
                self.attempt_payment(invoice, due)
            self.session.flush()
        delta = Counter(self.stats)
        delta.subtract(before)
        return {k: v for k, v in sorted(delta.items()) if v}


def summary(session: Session) -> dict:
    """Headline SaaS metrics: MRR/ARR, subscriptions by status, cash collected and at risk."""
    subs = session.scalars(select(Subscription)).all()
    by_status = Counter(s.status for s in subs)
    mrr = round(sum(s.plan.monthly_pence for s in subs if s.status in ("active", "past_due")))
    invoices = session.scalars(select(Invoice)).all()

    def total(status: str) -> int:
        return sum(i.total_pence for i in invoices if i.status == status)

    paid = [i for i in invoices if i.status == "paid"]
    return {
        "mrr_pence": mrr,
        "arr_pence": mrr * 12,
        "mrr": format_gbp(mrr),
        "subscriptions": {
            status: by_status.get(status, 0) for status in ("trialing", "active", "past_due", "canceled")
        },
        "collected_pence": total("paid"),
        "vat_collected_pence": sum(i.vat_pence for i in paid),
        "outstanding_pence": total("open"),
        "written_off_pence": total("uncollectible"),
        "invoices_recovered_by_dunning": sum(1 for i in paid if i.attempt_count > 1),
        "invoices_written_off": sum(1 for i in invoices if i.status == "uncollectible"),
    }

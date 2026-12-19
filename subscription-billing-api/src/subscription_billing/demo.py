"""Seeded six-month simulation of a small SaaS business, run through the real billing service.

Customers sign up, trial, upgrade, downgrade, cancel and occasionally have cards declined. The
billing run executes once a day, exactly as a scheduler would call ``POST /billing/run``.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select

from .config import Settings
from .database import Base, make_engine, make_session_factory
from .errors import DomainError
from .gateway import FakeGateway
from .models import Customer, Invoice, Subscription
from .money import format_gbp
from .services import Billing, summary

PLANS = [
    ("starter", "Starter", 1_900, "month", 14),
    ("team", "Team", 4_900, "month", 14),
    ("business", "Business", 12_900, "month", 0),
]
UPGRADE = {"starter": "team", "team": "business"}
DOWNGRADE = {"business": "team", "team": "starter"}
COUNTRIES = ["GB"] * 14 + ["IE", "IE", "DE", "FR", "NL", "US"]
CARDS = ["pm_card_ok"] * 88 + ["pm_card_insufficient_funds"] * 7 + ["pm_card_declined"] * 5


@dataclass
class MonthRow:
    """One line of the simulation report."""

    month: str
    signups: int
    mrr_pence: int
    active: int
    collected_pence: int
    failed: int
    recovered: int
    voluntary_churn: int
    involuntary_churn: int


def simulate(start: date = date(2026, 1, 1), days: int = 181, seed: int = 7) -> tuple[list[MonthRow], dict]:
    """Run the simulation; return a month-by-month table and the final summary report."""
    rng = random.Random(seed)
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    billing = Billing(session, FakeGateway(), Settings(database_url="sqlite://"))
    for code, name, amount, interval, trial in PLANS:
        billing.create_plan(code, name, amount, interval, trial)

    rows: list[MonthRow] = []
    month_stats: Counter = Counter()
    collected_before = 0
    customer_no = 0
    for offset in range(days):
        today = start + timedelta(days=offset)
        billing.run_billing(today)

        # New sign-ups: a little over one every two days, rising as marketing ramps up.
        for _ in range(sum(rng.random() < 0.45 + offset / 1_000 for _ in range(2))):
            customer_no += 1
            customer = billing.create_customer(
                f"Customer {customer_no:03d} Ltd",
                f"billing{customer_no:03d}@example.com",
                rng.choice(COUNTRIES),
                rng.choice(CARDS),
                today,
            )
            plan = rng.choices(["starter", "team", "business"], weights=[5, 4, 1])[0]
            billing.create_subscription(customer.id, plan, today)
            month_stats["signups"] += 1

        live = session.scalars(
            select(Subscription).where(Subscription.status.in_(("trialing", "active")))
        ).all()
        for sub in live:
            roll = rng.random()
            try:
                if roll < 0.002 and sub.plan.code in UPGRADE:
                    billing.change_plan(sub.id, UPGRADE[sub.plan.code], today)
                elif roll < 0.003 and sub.plan.code in DOWNGRADE:
                    billing.change_plan(sub.id, DOWNGRADE[sub.plan.code], today)
                elif roll < 0.0045 and not sub.cancel_at_period_end:
                    billing.cancel_subscription(sub.id, today, at_period_end=True)
            except DomainError:
                pass  # e.g. a period that ends today is rolled by tomorrow's run

        # Some customers with a hard decline update their card after the first reminder.
        for invoice in session.scalars(select(Invoice).where(Invoice.status == "open")).all():
            customer = session.get(Customer, invoice.customer_id)
            if customer.payment_method == "pm_card_declined" and rng.random() < 0.04:
                customer.payment_method = "pm_card_ok"
                billing.pay_invoice_now(invoice.id, today)
        session.commit()

        if (today + timedelta(days=1)).month != today.month:
            report = summary(session)
            rows.append(
                MonthRow(
                    month=f"{today:%b %Y}",
                    signups=month_stats["signups"],
                    mrr_pence=report["mrr_pence"],
                    active=report["subscriptions"]["active"] + report["subscriptions"]["past_due"],
                    collected_pence=report["collected_pence"] - collected_before,
                    failed=billing.stats["payments_failed"] - month_stats["failed_before"],
                    recovered=billing.stats["recovered_by_dunning"] - month_stats["recovered_before"],
                    voluntary_churn=billing.stats["canceled_customer_request"] - month_stats["vol_before"],
                    involuntary_churn=billing.stats["canceled_payment_failed"] - month_stats["invol_before"],
                )
            )
            collected_before = report["collected_pence"]
            month_stats = Counter(
                failed_before=billing.stats["payments_failed"],
                recovered_before=billing.stats["recovered_by_dunning"],
                vol_before=billing.stats["canceled_customer_request"],
                invol_before=billing.stats["canceled_payment_failed"],
            )

    final = summary(session)
    final["invoices_issued"] = billing.stats["invoices_issued"]
    session.close()
    engine.dispose()
    return rows, final


def render(rows: list[MonthRow], final: dict) -> str:
    """Format the simulation as a plain-text report."""
    header = (
        f"{'Month':<9} {'Sign-ups':>8} {'Paying':>7} {'MRR':>11} {'Collected':>12} "
        f"{'Declines':>8} {'Recovered':>9} {'Churn vol':>9} {'Churn invol':>11}"
    )
    lines = [header, "-" * len(header)]
    for r in rows:
        lines.append(
            f"{r.month:<9} {r.signups:>8} {r.active:>7} {format_gbp(r.mrr_pence):>11} "
            f"{format_gbp(r.collected_pence):>12} {r.failed:>8} {r.recovered:>9} "
            f"{r.voluntary_churn:>9} {r.involuntary_churn:>11}"
        )
    subs = final["subscriptions"]
    lines += [
        "",
        f"Final MRR {final['mrr']}  |  ARR {format_gbp(final['arr_pence'])}",
        f"Subscriptions: {subs['active']} active, {subs['past_due']} past due, "
        f"{subs['trialing']} trialing, {subs['canceled']} canceled",
        f"Invoices issued {final['invoices_issued']}  |  collected {format_gbp(final['collected_pence'])} "
        f"(incl. VAT {format_gbp(final['vat_collected_pence'])})",
        f"Failed invoices recovered: {final['invoices_recovered_by_dunning']}, "
        f"written off: {final['invoices_written_off']}  |  "
        f"outstanding {format_gbp(final['outstanding_pence'])}  |  "
        f"written off {format_gbp(final['written_off_pence'])}",
    ]
    return "\n".join(lines)

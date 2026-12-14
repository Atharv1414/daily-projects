"""Interest on late service charges, as the leases allow: simple daily interest at base rate plus 4%."""

from datetime import date
from decimal import Decimal

from .money import to_money

MARGIN = Decimal("4")


def annual_rate(base_rate: Decimal) -> Decimal:
    return base_rate + MARGIN


def days_late(due: date, paid: date) -> int:
    return max(0, (paid - due).days)


def late_interest(amount: Decimal, base_rate: Decimal, due: date, paid: date) -> Decimal:
    """Simple interest on an actual/365 basis, rounded to the penny."""
    daily = amount * annual_rate(base_rate) / Decimal(100) / Decimal(365)
    return to_money(daily * days_late(due, paid))

"""The annual budget: managing agent's fee (VAT standard rated) and the reserve fund."""

from decimal import Decimal

from .money import to_money

VAT_RATE = Decimal("0.20")


def management_fee_with_vat(fee_per_flat: Decimal, flats: int) -> Decimal:
    return to_money(fee_per_flat * flats * (1 + VAT_RATE))


def reserve_contribution(target: Decimal, balance: Decimal, planned: Decimal) -> Decimal:
    """Pay in the planned amount, but never past the target, and never a negative amount."""
    shortfall = max(Decimal(0), target - balance)
    return to_money(min(planned, shortfall))

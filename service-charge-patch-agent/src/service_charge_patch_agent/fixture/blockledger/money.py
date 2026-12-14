"""Money is held as Decimal pounds and converted to whole pence for allocation."""

from decimal import ROUND_HALF_UP, Decimal

PENNY = Decimal("0.01")


def to_money(value: object) -> Decimal:
    """Round to the nearest penny, halves away from zero (how the accounts are kept)."""
    return Decimal(str(value)).quantize(PENNY, rounding=ROUND_HALF_UP)


def pence(value: object) -> int:
    return int(to_money(value) * 100)


def pounds(amount_pence: int) -> Decimal:
    return (Decimal(amount_pence) / 100).quantize(PENNY)

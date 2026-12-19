"""Money helpers. All amounts are integer pence; Decimal is used only where fractions appear."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

#: VAT rates in basis points (2000 = 20%). Supplies to customers outside the UK are treated as
#: outside the scope of UK VAT, a deliberate simplification documented in docs/architecture.md.
VAT_RATES_BP: dict[str, int] = {"GB": 2000}


def round_half_up(value: Decimal) -> int:
    """Round a Decimal amount of pence to a whole penny, halves away from zero."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def prorate(amount_pence: int, used_days: int, period_days: int) -> int:
    """Return the share of ``amount_pence`` covering ``used_days`` of a ``period_days`` period."""
    if period_days <= 0:
        raise ValueError("period_days must be positive")
    if not 0 <= used_days <= period_days:
        raise ValueError("used_days must be between 0 and period_days")
    return round_half_up(Decimal(amount_pence) * Decimal(used_days) / Decimal(period_days))


def vat_rate_for(country: str) -> int:
    """VAT rate in basis points for a customer's two-letter country code."""
    return VAT_RATES_BP.get(country.upper(), 0)


def vat_on(net_pence: int, rate_bp: int) -> int:
    """VAT due on a net amount, rounded to the nearest penny."""
    return round_half_up(Decimal(net_pence) * Decimal(rate_bp) / Decimal(10_000))


def format_gbp(pence: int) -> str:
    """Format pence as pounds, e.g. ``-1234`` -> ``-£12.34``."""
    sign = "-" if pence < 0 else ""
    pounds, rem = divmod(abs(pence), 100)
    return f"{sign}£{pounds:,}.{rem:02d}"

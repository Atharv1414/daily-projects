"""Section 20 consultation (Landlord and Tenant Act 1985, s20 and the 2003 regulations).

Qualifying works need consultation if any one leaseholder would pay more than £250. A qualifying
long-term agreement (over 12 months) needs consultation if any leaseholder pays more than £100 a year.
"""

from decimal import Decimal

from .apportion import apportion
from .money import pounds

WORKS_THRESHOLD = Decimal("250")
QLTA_THRESHOLD = Decimal("100")


def contributions(cost_pence: int, shares: dict[str, object]) -> dict[str, Decimal]:
    return {flat: pounds(p) for flat, p in apportion(cost_pence, shares).items()}


def works_need_consultation(cost_pence: int, shares: dict[str, object]) -> bool:
    """True when the largest single contribution is more than £250 (exactly £250 does not)."""
    return max(contributions(cost_pence, shares).values()) > WORKS_THRESHOLD


def agreement_needs_consultation(annual_cost_pence: int, shares: dict[str, object], months: int) -> bool:
    if months <= 12:
        return False
    return max(contributions(annual_cost_pence, shares).values()) > QLTA_THRESHOLD


def recoverable_without_consultation(cost_pence: int, shares: dict[str, object]) -> dict[str, Decimal]:
    """If consultation was skipped, each leaseholder can be charged at most £250."""
    capped = {}
    for flat, amount in contributions(cost_pence, shares).items():
        capped[flat] = min(amount, WORKS_THRESHOLD)
    return capped

"""Pure business rules: plans, vouchers and the build decision. No database, no I/O.

The co-op builds a street cabinet's area only when enough households have pledged to
take a service AND the pledged money covers enough of the build cost. Both rules are
here, in pence, so the API, the seed data and the web preview (via the contract) agree.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum


class PremiseKind(StrEnum):
    HOME = "home"
    BUSINESS = "business"


class AreaStatus(StrEnum):
    GATHERING = "gathering"  # collecting pledges
    CONFIRMED = "confirmed"  # thresholds met, build month booked
    LIVE = "live"  # built and connected


@dataclass(frozen=True)
class Plan:
    code: str
    name: str
    download_mbps: int
    upload_mbps: int
    monthly_pence: int
    business_only: bool = False


PLANS: tuple[Plan, ...] = (
    Plan("village-150", "Village 150", 150, 30, 2600),
    Plan("town-500", "Town 500", 500, 100, 3300),
    Plan("gigabit-900", "Gigabit 900", 900, 900, 4200),
    Plan("business-900", "Business 900", 900, 900, 5500, business_only=True),
)
PLANS_BY_CODE = {p.code: p for p in PLANS}


@dataclass(frozen=True)
class Rules:
    take_up_threshold: float = 0.35  # share of premises that must pledge
    funding_threshold: float = 0.50  # share of build cost the pledges must cover
    months_counted: int = 24  # minimum contract length a pledge commits to
    gross_margin: float = 0.60  # share of each subscription left after wholesale costs
    rural_home_voucher_pence: int = 150_000
    rural_business_voucher_pence: int = 350_000


RULES = Rules()


def plan_allowed(plan: Plan, kind: PremiseKind) -> bool:
    return kind is PremiseKind.BUSINESS or not plan.business_only


def voucher_pence(kind: PremiseKind, rural: bool, rules: Rules = RULES) -> int:
    """Government-style gigabit vouchers (invented scheme): rural premises only."""
    if not rural:
        return 0
    if kind is PremiseKind.BUSINESS:
        return rules.rural_business_voucher_pence
    return rules.rural_home_voucher_pence


def pledge_value_pence(monthly_pence: int, voucher: int, rules: Rules = RULES) -> int:
    """What one pledge is worth to the build: its voucher plus margin over the minimum term."""
    return voucher + round(monthly_pence * rules.months_counted * rules.gross_margin)


@dataclass(frozen=True)
class BuildCase:
    premises: int
    pledged: int
    take_up: float
    pledged_value_pence: int
    build_cost_pence: int
    funding: float
    take_up_met: bool
    funding_met: bool
    pledges_still_needed: int
    value_still_needed_pence: int

    @property
    def go(self) -> bool:
        return self.take_up_met and self.funding_met


def build_case(
    premises: int,
    pledged: int,
    monthly_pence: int,
    vouchers_pence: int,
    build_cost_pence: int,
    rules: Rules = RULES,
) -> BuildCase:
    """Evaluates the two thresholds for an area from its running totals."""
    if premises <= 0:
        raise ValueError("an area needs at least one premise")
    if build_cost_pence <= 0:
        raise ValueError("build cost must be positive")
    value = pledge_value_pence(monthly_pence, vouchers_pence, rules)
    take_up = pledged / premises
    funding = value / build_cost_pence
    needed_pledges = max(0, _ceil(rules.take_up_threshold * premises) - pledged)
    needed_value = max(0, _ceil(rules.funding_threshold * build_cost_pence) - value)
    return BuildCase(
        premises=premises,
        pledged=pledged,
        take_up=round(take_up, 4),
        pledged_value_pence=value,
        build_cost_pence=build_cost_pence,
        funding=round(funding, 4),
        take_up_met=needed_pledges == 0,
        funding_met=needed_value == 0,
        pledges_still_needed=needed_pledges,
        value_still_needed_pence=needed_value,
    )


def _ceil(x: float) -> int:
    # Avoids float noise: 0.35 * 100 is 35.00000000000001 in binary floating point.
    return math.ceil(x - 1e-9)


def mask_email(email: str) -> str:
    """j***@example.org: enough for staff to recognise a pledge, not enough to harvest."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}" if domain else "***"


def format_pounds(pence: int) -> str:
    return f"£{pence / 100:,.0f}" if pence % 100 == 0 else f"£{pence / 100:,.2f}"

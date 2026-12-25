"""Every assumption in one place, named.

Corvane Leisure Trust, its six centres, its members and its prices are invented.
The section marked ``PLANTED TRUTH`` is used only by the data generator; the analysis
never reads it, and the tests use it to check that the analysis recovers it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TRUST = "Corvane Leisure Trust"

TIERS: tuple[str, ...] = ("off_peak", "standard", "premium", "concession")
TIER_LABELS = {
    "off_peak": "Off-Peak",
    "standard": "Standard",
    "premium": "Premium (gym + classes)",
    "concession": "Concession",
}

# Weekday hours (start of hour) when Off-Peak members cannot enter.
PEAK_HOURS: tuple[int, ...] = (16, 17, 18, 19)
OPEN_HOURS: tuple[int, ...] = tuple(range(6, 22))


@dataclass(frozen=True)
class Centre:
    name: str
    gym_capacity: int  # people the gym floor holds at once (fire certificate)
    members: int  # members on 1 January 2024
    in_pilot: bool


CENTRES: tuple[Centre, ...] = (
    Centre("Corvane Central", 130, 3200, True),
    Centre("Hollinsby", 100, 2400, False),
    Centre("Marrowfield", 85, 2300, True),
    Centre("Pennick Vale", 110, 2100, False),
    Centre("Stanbury Cross", 88, 2650, False),
    Centre("Wexcombe", 100, 1950, True),
)

# Prices before the pilot (GBP a month, all centres).
BASE_PRICES = {"off_peak": 24.0, "standard": 36.0, "premium": 48.0, "concession": 18.0}

FIRST_MONTH = "2024-01"
LAST_MONTH = "2026-06"  # last full month in the extract
PILOT_START = "2025-07"  # Standard rose from £36 to £39 at the three pilot centres
PILOT_PRICE = 39.0
SWIPE_MONTH = "2026-06"  # month of the access-control (turnstile) extract

# ---------------------------------------------------------------- decision criteria
# Agreed with the Finance Director and the Head of Operations before the analysis.
FUNDING_GAP = 140_000.0  # extra membership income needed over 12 months (GBP)
MAX_PEAK_UTILISATION = 0.95  # busiest weekday hour as a share of gym capacity
MAX_CONCESSION_LOSS = 0.02  # concession members may fall by at most 2%
PROJECTION_MONTHS = 12


@dataclass(frozen=True)
class PricingOption:
    code: str
    name: str
    description: str
    prices: dict[str, float] = field(default_factory=dict)  # tier -> price everywhere
    pct_all: float = 0.0  # or: every tier up by this share...
    frozen: tuple[str, ...] = ()  # ...except these
    centre_prices: dict[tuple[str, str], float] = field(default_factory=dict)  # local overrides


def _round_50p(x: float) -> float:
    return round(x * 2) / 2


OPTIONS: tuple[PricingOption, ...] = (
    PricingOption("A", "Hold prices", "Keep today's prices (Standard £39 at the pilot centres)."),
    PricingOption(
        "B",
        "Standard £39 everywhere",
        "Roll the pilot price out to the other three centres.",
        prices={"standard": 39.0},
    ),
    PricingOption(
        "C",
        "Everything +5%",
        "A flat 5% rise on every tier, to the nearest 50p, Concession included.",
        pct_all=0.05,
    ),
    PricingOption(
        "D",
        "Everything +5%, Concession frozen",
        "As C, with Concession held at £18.",
        pct_all=0.05,
        frozen=("concession",),
    ),
    PricingOption(
        "E",
        "D + Standard £41 at Stanbury Cross",
        "As D, with Standard at £41 at Stanbury Cross, the one gym over capacity on an "
        "average weekday evening, so more of its members choose Off-Peak.",
        pct_all=0.05,
        frozen=("concession",),
        centre_prices={("Stanbury Cross", "standard"): 41.0},
    ),
)

# Weekly gym visits and the share made on weekdays, used by the generator only.
# The analysis estimates visit rates from the turnstile extract.

# ---------------------------------------------------------------- PLANTED TRUTH
TRUE_MONTHLY_CHURN = {"off_peak": 0.034, "standard": 0.030, "premium": 0.024, "concession": 0.022}
TRUE_TIER_MIX = {"off_peak": 0.22, "standard": 0.46, "premium": 0.18, "concession": 0.14}
TRUE_JOIN_RATE = 0.031  # joiners a month as a share of the opening stock
TRUE_PILOT_CHURN_RATIO = 1.12  # Standard churn rises by 12% after +£3 (8.3%)
TRUE_PILOT_JOIN_RATIO = 0.91  # Standard joiners fall by 9%
TRUE_BASE_DOWNGRADE = 0.0010  # Standard -> Off-Peak a month without a price change
TRUE_PILOT_DOWNGRADE = 0.0060  # extra a month when the gap widens by £3
# A budget gym chain opens nearby in September 2025: churn rises at every centre.
TRUE_MARKET_SHOCK_FROM = "2025-09"
TRUE_MARKET_SHOCK = 1.10
TRUE_WEEKLY_VISITS = {"off_peak": 1.7, "standard": 2.3, "premium": 2.9, "concession": 2.0}
TRUE_WEEKDAY_SHARE = 0.76
SEED = 20261225

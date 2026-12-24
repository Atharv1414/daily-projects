"""Every assumption in one place, so Finance can argue with it.

Fenwater Energy is invented. Money is in pounds at 2026 prices, and the cost figures are
illustrative UK assumptions, not benchmarks. Project costs are sized for a centre of about fifty
advisers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

SEED = 20261224
CUSTOMERS = 250_000
YEAR_START = date(2025, 12, 1)
YEAR_END = date(2026, 11, 30)
BANK_HOLIDAYS = tuple(
    date.fromisoformat(d)
    for d in (
        "2025-12-25",
        "2025-12-26",
        "2026-01-01",
        "2026-04-03",
        "2026-04-06",
        "2026-05-04",
        "2026-05-25",
        "2026-08-31",
    )
)
OPEN_HOUR, CLOSE_HOUR = 8, 18  # Monday to Friday
SLOTS_PER_DAY = (CLOSE_HOUR - OPEN_HOUR) * 2


@dataclass(frozen=True)
class Reason:
    """Why customers get in touch. The rates are what the data generator plants."""

    id: str
    label: str
    failure: bool  # caused by us getting something wrong, or not doing it
    family: str
    rate: float  # first contacts per customer per year
    minutes: float  # handling time including wrap-up
    unresolved: float  # chance the first contact doesn't settle it


REASONS: tuple[Reason, ...] = (
    Reason("bill_high", "Bill higher than expected", True, "billing", 0.22, 9.6, 0.36),
    Reason("bill_estimated", "Bill was estimated", True, "billing", 0.17, 8.2, 0.30),
    Reason("bill_unclear", "Can't understand the bill", True, "billing", 0.12, 7.4, 0.24),
    Reason("refund_late", "Chasing a credit refund", True, "billing", 0.07, 6.8, 0.46),
    Reason("payment_wrong", "Direct Debit wrong or failed", True, "billing", 0.06, 8.4, 0.31),
    Reason("smart_fault", "Smart meter not sending readings", True, "meter", 0.09, 10.8, 0.58),
    Reason("moving", "Moving home", False, "account", 0.11, 11.4, 0.20),
    Reason("tariff", "Choosing or renewing a tariff", False, "account", 0.14, 9.2, 0.12),
    Reason("help_paying", "Help paying", False, "account", 0.07, 14.5, 0.33),
    Reason("give_reading", "Giving a meter reading", False, "meter", 0.12, 4.1, 0.05),
    Reason("book_smart", "Booking a smart meter", False, "meter", 0.06, 8.0, 0.16),
)
REASON = {r.id: r for r in REASONS}
VAGUE = ("general", "complaint")  # codes that say nothing about the cause

# How an unresolved problem comes back
RETURN_RATE = 0.80  # the rest give up
RETURN_DAYS = 5.5  # mean wait before trying again

# Contact centre
TEAMS = 24
CHANNELS = {"phone": 0.76, "chat": 0.13, "email": 0.11}
REPEAT_PHONE = 0.90  # people who come back mostly ring
AGENT_COST = 33_800  # salary, NI, pension, licence and desk, per full-time agent
HOURS_PER_WEEK = 37.5
SHRINKAGE = 0.32  # leave, sickness, training, breaks
ATTRITION = 0.26  # share of agents who leave each year
CHAT_AT_ONCE = 2.0
OFFLINE_OCCUPANCY = 0.85  # email and chat don't queue the way calls do
PATIENCE_MINUTES = 3.0  # mean time before a caller hangs up
SERVICE_LEVEL, ANSWER_SECONDS = 0.80, 30
OMBUDSMAN_COST = 460  # case fee plus our time to prepare it
OMBUDSMAN_RATE = 0.045  # share of problems needing four or more contacts that end there

# Case ownership pilot: six teams, last five months. Calls go to whoever is free.
PILOT_TEAMS = (3, 7, 10, 14, 19, 22)
PILOT_START = date(2026, 7, 1)
PILOT_REPEAT_EFFECT = 0.74  # planted: multiplies the chance of not settling it
PILOT_TIME_EFFECT = 1.07  # planted: multiplies handling time

# Finance
YEARS = 5
DISCOUNT_RATE = 0.08
WAGE_GROWTH = 0.03


@dataclass(frozen=True)
class Range:
    """A low, likely and high value: a triangular distribution."""

    low: float
    likely: float
    high: float

    @property
    def mean(self) -> float:
        return (self.low + self.likely + self.high) / 3


@dataclass(frozen=True)
class Option:
    id: str
    name: str
    summary: str
    setup: float
    yearly: float
    ramp: tuple[float, ...]  # share of the effect in place, by year
    prevented: dict[str, Range]  # share of first contacts that never need to happen
    ownership: bool = False  # uses the pilot's measured effects


_FIXES = {
    "bill_estimated": Range(0.25, 0.45, 0.60),
    "bill_unclear": Range(0.20, 0.40, 0.55),
    "bill_high": Range(0.05, 0.15, 0.25),
    "refund_late": Range(0.40, 0.65, 0.80),
    "payment_wrong": Range(0.10, 0.20, 0.35),
    "smart_fault": Range(0.10, 0.25, 0.40),
}
# The supplier's brochure says 30% of all contacts. This is what is left once the contacts that
# need an adviser, and the people who ring anyway, are taken out.
_BOT = {
    "give_reading": Range(0.15, 0.40, 0.60),
    "tariff": Range(0.05, 0.15, 0.30),
    "book_smart": Range(0.10, 0.25, 0.45),
    "bill_unclear": Range(0.02, 0.08, 0.20),
    "bill_estimated": Range(0.02, 0.08, 0.20),
}
_RAMP = (0.35, 0.85, 1.0, 1.0, 1.0)

OPTIONS: tuple[Option, ...] = (
    Option(
        "bot",
        "A. Chatbot",
        "Buy a chatbot to answer simple questions before they reach an adviser",
        90_000,
        110_000,
        (0.5, 0.9, 1.0, 1.0, 1.0),
        _BOT,
    ),
    Option(
        "fix",
        "B. Fix the causes",
        "Ask for a reading before estimating, refund credit automatically, rewrite the bill, "
        "and spot silent smart meters before the customer does",
        280_000,
        45_000,
        _RAMP,
        _FIXES,
    ),
    Option(
        "own",
        "C. Case ownership",
        "The adviser who takes a problem keeps it until it's settled",
        45_000,
        20_000,
        (0.6, 1.0, 1.0, 1.0, 1.0),
        {},
        ownership=True,
    ),
    Option(
        "both",
        "D. Fix and own",
        "Options B and C together",
        325_000,
        65_000,
        _RAMP,
        _FIXES,
        ownership=True,
    ),
)

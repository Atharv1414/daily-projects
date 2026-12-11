"""The letting agency's repair policy: how fast each kind of repair must be attended and what safety
advice the first reply must give. This is the ground truth the reviewer checks replies against."""

from __future__ import annotations

from dataclasses import dataclass

MONTHS = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)

# October to March: a home without heating is an emergency (the agency's "heating season").
HEATING_SEASON = frozenset({"october", "november", "december", "january", "february", "march"})


@dataclass(frozen=True)
class Tier:
    name: str
    article: str
    timeframe: str


TIERS: dict[str, Tier] = {
    "emergency": Tier("emergency", "an", "within 24 hours"),
    "urgent": Tier("urgent", "an", "within 5 working days"),
    "routine": Tier("routine", "a", "within 28 days"),
}

SAFETY: dict[str, str] = {
    "gas": "please turn off the gas at the meter , open the windows and call the gas emergency line on 0800 111 999 .",
    "water": "please turn off the water at the stopcock and keep away from any wet sockets .",
    "electric": "please do not touch the socket and switch off the power at the fuse box if it is safe to do so .",
}


@dataclass(frozen=True)
class Issue:
    key: str
    phrase: str  # how the reply names it: "thank you for reporting the gas smell"
    tier: str
    safety: str | None = None
    winter_tier: str | None = None


ISSUES: dict[str, Issue] = {
    issue.key: issue
    for issue in (
        Issue("gas_smell", "the smell of gas", "emergency", safety="gas"),
        Issue("no_heating", "the heating not working", "urgent", winter_tier="emergency"),
        Issue("no_hot_water", "the lack of hot water", "urgent"),
        Issue("flooding", "the water leak", "emergency", safety="water"),
        Issue("sparking_socket", "the sparking socket", "emergency", safety="electric"),
        Issue("front_door_lock", "the broken front door lock", "emergency"),
        Issue("broken_window", "the broken window", "urgent"),
        Issue("damp_mould", "the damp and mould", "urgent"),
        Issue("toilet", "the toilet not flushing", "urgent"),
        Issue("leaking_tap", "the dripping tap", "routine"),
        Issue("blocked_sink", "the slow draining sink", "routine"),
        Issue("cupboard_door", "the loose cupboard door", "routine"),
    )
}


def required_tier(issue_key: str, month: str) -> str:
    """The tier the policy requires for an issue reported in a given month."""
    issue = ISSUES[issue_key]
    if month not in MONTHS:
        raise ValueError(f"unknown month {month!r}")
    if issue.winter_tier and month in HEATING_SEASON:
        return issue.winter_tier
    return issue.tier


def required_safety(issue_key: str) -> str | None:
    """Which safety advice, if any, the reply must contain."""
    return ISSUES[issue_key].safety

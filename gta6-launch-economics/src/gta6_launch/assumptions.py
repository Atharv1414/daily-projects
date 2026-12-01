"""Assumptions: every number the project had to estimate, as (low, base, high) with the reasoning.

"Low" always means the low outcome for the quantity being estimated (less money to Take-Two, fewer units, less
money to streamers). Facts from facts.py are never repeated here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Assumption:
    key: str
    low: float
    base: float
    high: float
    unit: str
    why: str

    def get(self, scenario: str) -> float:
        return {"low": self.low, "base": self.base, "high": self.high}[scenario]


SCENARIOS = ("low", "base", "high")

ASSUMPTIONS: dict[str, Assumption] = {
    a.key: a
    for a in [
        # --- Where the $3.79bn goes ---
        Assumption(
            "tax_share",
            0.09,
            0.07,
            0.05,
            "share of retail",
            "Sales tax / VAT inside the retail figure. US prices exclude tax; European, UK and most other "
            "prices include VAT of about 20%. If 35-55% of spend is in VAT-inclusive markets, tax is 5-9%.",
        ),
        Assumption(
            "digital_share",
            0.70,
            0.78,
            0.85,
            "share of sales",
            "Share of copies bought from digital stores. Boxed copies contain only a download code; "
            "console games sold 60-75% digitally before GTA VI, and launch-day buyers skew digital.",
        ),
        Assumption(
            "platform_fee",
            0.30,
            0.30,
            0.27,
            "share of digital sales",
            "Store fee kept by Sony or Microsoft on digital sales. The standard is 30%; the largest "
            "publishers are reported to negotiate slightly less.",
        ),
        Assumption(
            "physical_keep",
            0.55,
            0.60,
            0.65,
            "share of boxed sales",
            "Publisher share of a boxed copy's pre-tax price after the retailer margin (about 25%) and the "
            "console maker's per-unit royalty.",
        ),
        # --- How many copies the $3.79bn implies ---
        Assumption(
            "ultimate_share",
            0.45,
            0.35,
            0.25,
            "share of copies",
            "Share of buyers choosing the $99.99 Ultimate Edition. More Ultimate buyers means fewer copies "
            "for the same money, so the 'low units' case has the highest share.",
        ),
        Assumption(
            "price_index",
            1.00,
            0.95,
            0.90,
            "x US price",
            "Average pre-tax price outside the US relative to the US list price (regional pricing in "
            "Latin America, Asia and Eastern Europe pulls it below 1).",
        ),
        # --- Take-Two's business without GTA VI in Oct-Dec 2026 ---
        Assumption(
            "baseline_ex_gta6",
            1760,
            1600,
            1437,
            "$m",
            "Net Bookings the rest of Take-Two would make in Oct-Dec 2026 without GTA VI. High end: same as "
            "Oct-Dec 2025 ($1.76bn). Low end: that figure cut by the 18% fall Take-Two reported for Jul-Sep "
            "2026 ($1.44bn). Ordered so that 'low' gives the lowest implied GTA VI figure.",
        ),
        # --- What streamers earned ---
        Assumption(
            "rate_twitch",
            0.020,
            0.040,
            0.080,
            "$ per hour watched",
            "Creator income from subscriptions, Bits and ads per hour watched on Twitch. Published "
            "benchmarks run from $0.02 (small channels) to $0.10 (large, ad-running channels).",
        ),
        Assumption(
            "rate_youtube",
            0.015,
            0.035,
            0.070,
            "$ per hour watched",
            "Creator income from ads, Super Chat and memberships per hour watched on YouTube live. Live "
            "streams earn less per hour than edited video.",
        ),
        Assumption(
            "rate_kick",
            0.020,
            0.045,
            0.090,
            "$ per hour watched",
            "Creator income per hour watched on Kick: creators keep 95% of subscriptions, and Kick pays "
            "hourly incentives to eligible creators.",
        ),
        Assumption(
            "youtube_share_top",
            0.60,
            0.70,
            0.80,
            "share",
            "Share of TheBurntPeanut's launch-week hours that were on YouTube ('the majority', per Streams "
            "Charts); the rest on Twitch.",
        ),
        # --- What the free coverage was worth to Take-Two ---
        Assumption(
            "ads_per_hour",
            2,
            4,
            6,
            "30-second ads per hour",
            "How many 30-second video ads one hour of attention is worth if bought instead. TV carries about "
            "12 minutes of ads per hour; online video carries far fewer.",
        ),
        Assumption(
            "cpm",
            10,
            20,
            30,
            "$ per 1,000 ads",
            "Cost of 1,000 online video ad impressions aimed at young adult gamers.",
        ),
    ]
}

# Share of each platform's monetisation that reaches the creator (published platform terms, rounded).
CREATOR_SHARE = {"twitch": 0.50, "youtube": 0.60, "kick": 0.90}


def scenario(name: str) -> dict[str, float]:
    if name not in SCENARIOS:
        raise ValueError(f"unknown scenario {name!r}")
    return {k: a.get(name) for k, a in ASSUMPTIONS.items()}

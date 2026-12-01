"""Who earned what: the $3.79bn split, the copies it implies, the guidance check, and what streamers earned."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from gta6_launch.assumptions import ASSUMPTIONS, CREATOR_SHARE, scenario
from gta6_launch.facts import v

PLATFORMS = ("twitch", "youtube", "kick")


@dataclass(frozen=True)
class Split:
    """Where day-one retail sales went, in $m. The five parts add up to the retail total."""

    retail: float
    tax: float
    store_fees: float  # Sony / Microsoft digital store fee
    boxed_channel: float  # retailer margin + console maker's royalty on boxed copies
    take_two: float
    units_m: float
    asp: float
    extra_day_one_units_m: float
    take_two_per_unit: float

    def parts(self) -> dict[str, float]:
        return {
            "Sales tax / VAT": self.tax,
            "Sony & Microsoft store fees": self.store_fees,
            "Retailers & console royalties": self.boxed_channel,
            "Take-Two (Rockstar)": self.take_two,
        }


def split(p: dict[str, float], retail: float | None = None) -> Split:
    retail = v("day1_retail") if retail is None else retail
    tax = retail * p["tax_share"]
    ex_tax = retail - tax
    digital, boxed = ex_tax * p["digital_share"], ex_tax * (1 - p["digital_share"])
    fees = digital * p["platform_fee"]
    boxed_channel = boxed * (1 - p["physical_keep"])
    take_two = ex_tax - fees - boxed_channel
    asp = ((1 - p["ultimate_share"]) * v("price_standard") + p["ultimate_share"] * v("price_ultimate")) * p[
        "price_index"
    ]
    units = ex_tax / asp
    return Split(
        retail=retail,
        tax=tax,
        store_fees=fees,
        boxed_channel=boxed_channel,
        take_two=take_two,
        units_m=units,
        asp=asp,
        extra_day_one_units_m=units - v("prerelease_units"),
        take_two_per_unit=take_two / units,
    )


@dataclass(frozen=True)
class GuidanceCheck:
    """How day one compares with what Take-Two's own outlook implied for GTA VI in Oct-Dec 2026."""

    implied_low: float  # $m of GTA VI Net Bookings implied by the outlook
    implied_high: float
    day_one_take_two: float
    coverage_low: float  # day one / implied_high
    coverage_high: float  # day one / implied_low


def guidance_check(day_one_take_two: float) -> GuidanceCheck:
    base_hi = ASSUMPTIONS["baseline_ex_gta6"].low  # the biggest baseline leaves the least for GTA VI
    base_lo = ASSUMPTIONS["baseline_ex_gta6"].high
    implied_low = v("q3_guide_low") - base_hi
    implied_high = v("q3_guide_high") - base_lo
    return GuidanceCheck(
        implied_low=implied_low,
        implied_high=implied_high,
        day_one_take_two=day_one_take_two,
        coverage_low=day_one_take_two / implied_high,
        coverage_high=day_one_take_two / implied_low,
    )


@dataclass(frozen=True)
class Streaming:
    """Launch-week streaming money, in $m."""

    hours_m: dict[str, float]
    creators: dict[str, float]
    platforms: dict[str, float]
    creators_total: float
    platforms_total: float
    top_streamer: float
    speed_day_one: float
    media_value: float

    def as_row(self) -> dict[str, float]:
        d = {f"creators_{k}": x for k, x in self.creators.items()}
        d.update({f"platform_{k}": x for k, x in self.platforms.items()})
        d.update({k: x for k, x in asdict(self).items() if isinstance(x, float)})
        return d


def platform_hours() -> dict[str, float]:
    shares = {p: v(f"prelaunch_{p}_share") for p in PLATFORMS}
    total = sum(shares.values())
    return {p: v("hours_week1") * s / total for p, s in shares.items()}


def streaming(p: dict[str, float]) -> Streaming:
    hours = platform_hours()
    creators = {k: hours[k] * p[f"rate_{k}"] for k in PLATFORMS}
    platforms = {k: creators[k] * (1 - CREATOR_SHARE[k]) / CREATOR_SHARE[k] for k in PLATFORMS}
    top_rate = p["youtube_share_top"] * p["rate_youtube"] + (1 - p["youtube_share_top"]) * p["rate_twitch"]
    # IShowSpeed streamed on YouTube and Twitch; split evenly as no breakdown is published.
    speed_rate = (p["rate_youtube"] + p["rate_twitch"]) / 2
    return Streaming(
        hours_m=hours,
        creators=creators,
        platforms=platforms,
        creators_total=sum(creators.values()),
        platforms_total=sum(platforms.values()),
        top_streamer=v("top_streamer_hours") * top_rate,
        speed_day_one=v("speed_day1_hours") * speed_rate,
        media_value=v("hours_week1") * p["ads_per_hour"] * p["cpm"] / 1000,
    )


def summary(name: str) -> dict[str, float]:
    p = scenario(name)
    s, st = split(p), streaming(p)
    out = {k: x for k, x in asdict(s).items()}
    out.update(st.as_row())
    out["creators_per_take_two_dollar"] = st.creators_total / s.take_two
    return out


def monte_carlo(n: int = 20_000, seed: int = 6) -> dict[str, np.ndarray]:
    """Draw every assumption independently from a triangular(low, base, high) distribution."""
    rng = np.random.default_rng(seed)
    draws = {}
    for k, a in ASSUMPTIONS.items():
        lo, hi = min(a.low, a.high), max(a.low, a.high)
        draws[k] = rng.triangular(lo, a.base, hi, n) if lo < hi else np.full(n, a.base)
    retail = v("day1_retail")
    ex_tax = retail * (1 - draws["tax_share"])
    take_two = ex_tax * (
        draws["digital_share"] * (1 - draws["platform_fee"]) + (1 - draws["digital_share"]) * draws["physical_keep"]
    )
    asp = ((1 - draws["ultimate_share"]) * v("price_standard") + draws["ultimate_share"] * v("price_ultimate")) * draws[
        "price_index"
    ]
    hours = platform_hours()
    creators = sum(hours[k] * draws[f"rate_{k}"] for k in PLATFORMS)
    media = v("hours_week1") * draws["ads_per_hour"] * draws["cpm"] / 1000
    return {"take_two": take_two, "units": ex_tax / asp, "creators": creators, "media_value": media}


def percentiles(x: np.ndarray) -> dict[str, float]:
    p10, p50, p90 = np.percentile(x, [10, 50, 90])
    return {"p10": float(p10), "p50": float(p50), "p90": float(p90)}

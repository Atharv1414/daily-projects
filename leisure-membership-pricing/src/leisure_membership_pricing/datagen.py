"""Seeded synthetic extracts: membership spells, the price list and turnstile swipes.

The membership CRM exports one row per *spell*: a member in one tier at one centre,
from a start date to an end date (blank if still active). A tier change closes one
spell and opens another. The export has the faults real ones have: duplicate rows,
inconsistent spellings, test accounts, a few impossible dates.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as c

_WEEKDAY_PROFILE = np.array(
    [0.055, 0.080, 0.060, 0.040, 0.035, 0.040, 0.050, 0.040, 0.038, 0.048]
    + [0.085, 0.115, 0.118, 0.090, 0.060, 0.046]
)
_WEEKEND_PROFILE = np.array(
    [0.015, 0.050, 0.090, 0.110, 0.120, 0.115, 0.100, 0.090, 0.080, 0.070]
    + [0.055, 0.040, 0.030, 0.020, 0.010, 0.005]
)


def hour_profile(tier: str, day_type: str) -> np.ndarray:
    """Share of a member's visits in each opening hour (sums to 1)."""
    if day_type == "weekend":
        p = _WEEKEND_PROFILE.copy()
    else:
        p = _WEEKDAY_PROFILE.copy()
        if tier == "off_peak":
            for h in c.PEAK_HOURS:
                p[c.OPEN_HOURS.index(h)] = 0.0
            p[c.OPEN_HOURS.index(10) : c.OPEN_HOURS.index(15)] *= 1.6
    return p / p.sum()


def months() -> pd.PeriodIndex:
    return pd.period_range(c.FIRST_MONTH, c.LAST_MONTH, freq="M")


@dataclass
class Extracts:
    spells: pd.DataFrame  # raw CRM export (messy)
    prices: pd.DataFrame  # price list with effective dates
    swipes: pd.DataFrame  # turnstile visits for one month, by centre, tier, day type, hour


def _join_season(m: pd.Period) -> float:
    return {1: 1.7, 9: 1.25, 7: 0.8, 8: 0.8, 12: 0.6}.get(m.month, 1.0)


def _churn_season(m: pd.Period) -> float:
    return {7: 1.15, 8: 1.15, 12: 1.1, 1: 0.9}.get(m.month, 1.0)


def generate(seed: int = c.SEED, scale: float = 1.0) -> Extracts:
    """Simulate 30 months of membership month by month, then export it."""
    rng = np.random.default_rng(seed)
    periods = months()
    pilot = pd.Period(c.PILOT_START, "M")
    shock = pd.Period(c.TRUE_MARKET_SHOCK_FROM, "M")
    tier_names = np.array(c.TIERS)
    centre_names = np.array([ce.name for ce in c.CENTRES])
    in_pilot = np.array([ce.in_pilot for ce in c.CENTRES])
    churn = np.array([c.TRUE_MONTHLY_CHURN[t] for t in c.TIERS])
    mix = np.array([c.TRUE_TIER_MIX[t] for t in c.TIERS])
    std, off = c.TIERS.index("standard"), c.TIERS.index("off_peak")
    base_stock = np.array([ce.members * scale for ce in c.CENTRES])

    # live spells as parallel arrays: member id, centre index, tier index, start day
    sizes = np.round(base_stock).astype(int)
    cen = np.repeat(np.arange(len(c.CENTRES)), sizes)
    tie = rng.choice(len(c.TIERS), size=cen.size, p=mix)
    mid = np.arange(100_001, 100_001 + cen.size)
    start = pd.Timestamp("2019-01-01") + pd.to_timedelta(rng.integers(0, 1800, cen.size), unit="D")
    start = start.to_numpy()
    next_member = int(mid.max()) + 1
    closed: list[pd.DataFrame] = []

    def close(mask: np.ndarray, end: pd.Timestamp, reason: str) -> None:
        closed.append(
            pd.DataFrame(
                dict(
                    member_id=mid[mask],
                    centre=centre_names[cen[mask]],
                    tier=tier_names[tie[mask]],
                    start=start[mask],
                    end=end,
                    reason=reason,
                )
            )
        )

    for m in periods:
        treated = (m >= pilot) & in_pilot[cen] & (tie == std)
        p_leave = churn[tie] * _churn_season(m) * (c.TRUE_MARKET_SHOCK if m >= shock else 1.0)
        p_leave = np.where(treated, p_leave * c.TRUE_PILOT_CHURN_RATIO, p_leave)
        p_down = np.where(tie == std, c.TRUE_BASE_DOWNGRADE, 0.0)
        p_down = np.where(treated, p_down + c.TRUE_PILOT_DOWNGRADE, p_down)
        u = rng.random(cen.size)
        leave = u < p_leave
        down = ~leave & (u < p_leave + p_down)
        end = m.end_time.normalize()
        close(leave, end, "Left")
        close(down, end, "Changed tier")
        nxt = m + 1
        # a tier change opens an Off-Peak spell on the 1st of next month
        new_start = np.where(down, nxt.start_time.to_datetime64(), start)
        keep = ~leave
        mid, cen, tie, start = mid[keep], cen[keep], np.where(down, off, tie)[keep], new_start[keep]
        if nxt > periods[-1]:
            continue
        lam = c.TRUE_JOIN_RATE * base_stock[:, None] * mix[None, :] * _join_season(nxt)
        if nxt >= pilot:
            lam[in_pilot, std] *= c.TRUE_PILOT_JOIN_RATIO
        n_new = rng.poisson(lam)
        jc, jt = np.nonzero(n_new)
        reps = n_new[jc, jt]
        jc, jt = np.repeat(jc, reps), np.repeat(jt, reps)
        days = rng.integers(0, nxt.days_in_month, jc.size)
        js = (nxt.start_time + pd.to_timedelta(days, unit="D")).to_numpy()
        mid = np.concatenate([mid, np.arange(next_member, next_member + jc.size)])
        next_member += jc.size
        cen, tie, start = np.concatenate([cen, jc]), np.concatenate([tie, jt]), np.concatenate([start, js])

    closed.append(
        pd.DataFrame(
            dict(
                member_id=mid,
                centre=centre_names[cen],
                tier=tier_names[tie],
                start=start,
                end=pd.NaT,
                reason="",
            )
        )
    )
    rows = pd.concat(closed, ignore_index=True)

    spells = rows.sort_values(["start", "member_id"]).reset_index(drop=True)
    spells.insert(0, "spell_id", [f"SP{i:06d}" for i in range(1, len(spells) + 1)])
    swipes = _swipes(rng, spells)
    raw = _make_messy(rng, spells)
    return Extracts(spells=raw, prices=_price_list(), swipes=swipes)


def _price_list() -> pd.DataFrame:
    rows = []
    for ce in c.CENTRES:
        for t in c.TIERS:
            rows.append(
                dict(centre=ce.name, tier=t, effective_from="2023-04-01", monthly_price=c.BASE_PRICES[t])
            )
        if ce.in_pilot:
            rows.append(
                dict(
                    centre=ce.name,
                    tier="standard",
                    effective_from=f"{c.PILOT_START}-01",
                    monthly_price=c.PILOT_PRICE,
                )
            )
    return pd.DataFrame(rows)


def _swipes(rng: np.random.Generator, spells: pd.DataFrame) -> pd.DataFrame:
    m = pd.Period(c.SWIPE_MONTH, "M")
    days = pd.date_range(m.start_time, m.end_time, freq="D")
    n_days = {"weekday": int((days.day_of_week < 5).sum()), "weekend": int((days.day_of_week >= 5).sum())}
    live = spells[(spells["start"] <= m.end_time) & (spells["end"].isna() | (spells["end"] >= m.start_time))]
    counts = live.groupby(["centre", "tier"]).size()
    rows = []
    for (centre, tier), n in counts.items():
        weekly = c.TRUE_WEEKLY_VISITS[tier]
        for day_type, share in (("weekday", c.TRUE_WEEKDAY_SHARE), ("weekend", 1 - c.TRUE_WEEKDAY_SHARE)):
            per_day = n * weekly * share / (5 if day_type == "weekday" else 2)
            profile = hour_profile(tier, day_type)
            for h, p in zip(c.OPEN_HOURS, profile, strict=True):
                lam = per_day * p * n_days[day_type]
                rows.append(
                    dict(centre=centre, tier=tier, day_type=day_type, hour=h, visits=int(rng.poisson(lam)))
                )
    return pd.DataFrame(rows)


_CENTRE_VARIANTS = {
    "Hollinsby": ["hollinsby", "Hollinsby "],
    "Marrowfield": ["MARROWFIELD", "Marrowfield LC"],
    "Corvane Central": ["Corvane Central ", "corvane central"],
    "Pennick Vale": ["Pennick  Vale"],
    "Stanbury Cross": ["Stanbury X"],
    "Wexcombe": ["wexcombe"],
}
_TIER_EXPORT = {
    "off_peak": "Off Peak",
    "standard": "Standard",
    "premium": "Premium",
    "concession": "Concession",
}
_TIER_VARIANTS = {
    "off_peak": ["OFF-PEAK", "offpeak"],
    "standard": ["STANDARD", "standard "],
    "premium": ["Premium+Classes"],
    "concession": ["Conc."],
}


def _make_messy(rng: np.random.Generator, spells: pd.DataFrame) -> pd.DataFrame:
    """Format like the CRM export and add the faults it really has."""
    out = spells.copy()
    out["tier"] = out["tier"].map(_TIER_EXPORT)
    n = len(out)

    idx = rng.choice(n, size=int(n * 0.04), replace=False)
    for i in idx:
        out.at[i, "centre"] = rng.choice(_CENTRE_VARIANTS[out.at[i, "centre"]])
    idx = rng.choice(n, size=int(n * 0.03), replace=False)
    for i in idx:
        key = {v: k for k, v in _TIER_EXPORT.items()}[out.at[i, "tier"]]
        out.at[i, "tier"] = rng.choice(_TIER_VARIANTS[key])

    out["start_date"] = out["start"].dt.strftime("%d/%m/%Y")
    out["end_date"] = out["end"].dt.strftime("%d/%m/%Y").fillna("")
    out = out.drop(columns=["start", "end"]).rename(columns={"reason": "end_reason"})

    # end date before start date: a keying error in the CRM
    closed = np.flatnonzero(out["end_date"].ne("").to_numpy())
    bad = rng.choice(closed, size=max(3, int(len(closed) * 0.002)), replace=False)
    for i in bad:
        out.at[i, "end_date"], out.at[i, "start_date"] = out.at[i, "start_date"], out.at[i, "end_date"]
    # missing tier
    for i in rng.choice(n, size=max(2, int(n * 0.001)), replace=False):
        out.at[i, "tier"] = ""
    # exact duplicate rows from a re-run export
    dups = out.iloc[rng.choice(n, size=int(n * 0.006), replace=False)]
    # staff test accounts
    tests = pd.DataFrame(
        [
            dict(
                spell_id=f"SPT{i:03d}",
                member_id=f"TEST{i:03d}",
                centre="Corvane Central",
                tier="Premium",
                end_reason="",
                start_date="01/03/2025",
                end_date="",
            )
            for i in range(1, 6)
        ]
    )
    out = pd.concat([out, dups, tests], ignore_index=True)
    out = out.sample(frac=1.0, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
    out["member_id"] = out["member_id"].astype(str)
    return out[["spell_id", "member_id", "centre", "tier", "start_date", "end_date", "end_reason"]]


def write(extracts: Extracts, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    extracts.spells.to_csv(folder / "membership_spells.csv", index=False)
    extracts.prices.to_csv(folder / "price_list.csv", index=False)
    extracts.swipes.to_csv(folder / "turnstile_swipes.csv", index=False)

"""How full is each gym, hour by hour, and how full would it be with a different member mix?

Turnstile swipes for one month give visits per member per hour for each centre and
tier. Average stay is about an hour, so visits in an hour approximate people on the
floor, which is compared with the capacity on the fire certificate.
"""

from __future__ import annotations

import pandas as pd

from . import config as c

CAPACITY = {ce.name: ce.gym_capacity for ce in c.CENTRES}


def day_counts(month: str = c.SWIPE_MONTH) -> dict[str, int]:
    m = pd.Period(month, "M")
    days = pd.date_range(m.start_time, m.end_time, freq="D")
    return {"weekday": int((days.day_of_week < 5).sum()), "weekend": int((days.day_of_week >= 5).sum())}


def visit_rates(swipes: pd.DataFrame, members: dict[tuple[str, str], float]) -> pd.DataFrame:
    """Visits per member per day in each hour, by centre, tier, day type and hour."""
    days = day_counts()
    out = swipes.copy()
    n = out.apply(lambda r: members[(r["centre"], r["tier"])], axis=1)
    out["rate"] = out["visits"] / n / out["day_type"].map(days)
    return out[["centre", "tier", "day_type", "hour", "rate"]]


def utilisation(rates: pd.DataFrame, members: dict[tuple[str, str], float]) -> pd.DataFrame:
    """People on the gym floor as a share of capacity, by centre, day type and hour."""
    r = rates.copy()
    r["people"] = r["rate"] * r.apply(lambda x: members.get((x["centre"], x["tier"]), 0.0), axis=1)
    u = r.groupby(["centre", "day_type", "hour"], as_index=False)["people"].sum()
    u["utilisation"] = u["people"] / u["centre"].map(CAPACITY)
    return u


def peak_summary(util: pd.DataFrame, threshold: float = 0.9) -> pd.DataFrame:
    """Busiest weekday hour and the number of weekday hours above ``threshold`` per centre."""
    wd = util[util["day_type"] == "weekday"]
    rows = []
    for centre, g in wd.groupby("centre"):
        top = g.loc[g["utilisation"].idxmax()]
        rows.append(
            dict(
                centre=centre,
                busiest_hour=int(top["hour"]),
                peak_utilisation=float(top["utilisation"]),
                hours_over=int((g["utilisation"] > threshold).sum()),
            )
        )
    return pd.DataFrame(rows).sort_values("peak_utilisation", ascending=False).reset_index(drop=True)

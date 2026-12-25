"""Monthly membership panel: members, joiners, leavers and tier changes by centre and tier."""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as c


def _month_index(ts: pd.Series, first: pd.Period) -> pd.Series:
    p = ts.dt.to_period("M")
    return (p.dt.year - first.year) * 12 + (p.dt.month - first.month)


def monthly_panel(spells: pd.DataFrame) -> pd.DataFrame:
    """One row per centre, tier and month.

    ``members`` counts spells live at any point in the month; ``leavers`` and
    ``downgrades`` are spells that ended in the month for that reason; ``joiners``
    are members whose first ever spell started in the month.
    """
    first = pd.Period(c.FIRST_MONTH, "M")
    last = pd.Period(c.LAST_MONTH, "M")
    n_months = (last.year - first.year) * 12 + last.month - first.month + 1

    s = spells.copy()
    s["m0"] = _month_index(s["start"], first).clip(lower=0)
    s["m1"] = _month_index(s["end"].fillna(last.end_time), first).clip(upper=n_months - 1)
    s = s[s["m1"] >= 0]
    first_start = spells.groupby("member_id")["start"].transform("min")
    s["is_join"] = (spells.loc[s.index, "start"] == first_start.loc[s.index]) & (
        spells.loc[s.index, "start"] >= first.start_time
    )

    frames = []
    for (centre, tier), g in s.groupby(["centre", "tier"]):
        diff = np.zeros(n_months + 1)
        np.add.at(diff, g["m0"].to_numpy(), 1)
        np.add.at(diff, g["m1"].to_numpy() + 1, -1)
        members = np.cumsum(diff)[:n_months]
        ended = g[g["end"].notna()]
        leavers = np.bincount(ended.loc[ended["status"] == "left", "m1"], minlength=n_months)
        downs = np.bincount(ended.loc[ended["status"] == "switched", "m1"], minlength=n_months)
        joins = np.bincount(g.loc[g["is_join"], "m0"], minlength=n_months)
        frames.append(
            pd.DataFrame(
                dict(
                    centre=centre,
                    tier=tier,
                    month=pd.period_range(first, last, freq="M"),
                    members=members.astype(int),
                    joiners=joins[:n_months],
                    leavers=leavers[:n_months],
                    downgrades=downs[:n_months],
                )
            )
        )
    panel = pd.concat(frames, ignore_index=True)
    pilot = {ce.name: ce.in_pilot for ce in c.CENTRES}
    panel["pilot_centre"] = panel["centre"].map(pilot)
    panel["post"] = panel["month"] >= pd.Period(c.PILOT_START, "M")
    return panel


def current_prices(prices: pd.DataFrame, on: str = c.LAST_MONTH) -> dict[tuple[str, str], float]:
    """Price in force for each (centre, tier) at the end of ``on``."""
    day = pd.Period(on, "M").end_time
    p = prices.assign(effective_from=pd.to_datetime(prices["effective_from"]))
    p = p[p["effective_from"] <= day].sort_values("effective_from")
    last = p.groupby(["centre", "tier"]).last()["monthly_price"]
    return {k: float(v) for k, v in last.items()}


def monthly_income(panel: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """Membership income by month, using the price in force in each month."""
    rows = []
    for m in panel["month"].unique():
        cur = current_prices(prices, str(m))
        sub = panel[panel["month"] == m]
        income = sum(cur[(r.centre, r.tier)] * r.members for r in sub.itertuples())
        rows.append(dict(month=m, members=int(sub["members"].sum()), income=income))
    return pd.DataFrame(rows)

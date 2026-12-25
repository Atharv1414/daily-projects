"""What did the £3 Standard price pilot do? Difference in differences, with a placebo.

Three centres raised Standard from £36 to £39 in July 2025; three did not. Comparing
the change at pilot centres with the change at the others removes seasonality and
trust-wide trends that a simple before-and-after would wrongly credit to the price.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as c

PRICE_CHANGE = (c.PILOT_PRICE - c.BASE_PRICES["standard"]) / c.BASE_PRICES["standard"]


@dataclass(frozen=True)
class Estimate:
    point: float
    low: float
    high: float

    def covers(self, x: float) -> bool:
        return self.low <= x <= self.high


@dataclass(frozen=True)
class PilotResult:
    churn_ratio: Estimate  # relative change in monthly Standard churn
    join_ratio: Estimate  # relative change in Standard joiners
    extra_downgrade: Estimate  # extra Standard -> Off-Peak moves a month (rate)
    placebo_churn_ratio: Estimate  # same test on a fake start date before the pilot
    churn_before: tuple[float, float]  # pilot, other centres
    churn_after: tuple[float, float]
    price_change: float = PRICE_CHANGE

    @property
    def churn_elasticity(self) -> Estimate:
        return _scale(self.churn_ratio, lambda r: (r - 1) / self.price_change)

    @property
    def join_elasticity(self) -> Estimate:
        return _scale(self.join_ratio, lambda r: (r - 1) / self.price_change)

    @property
    def downgrade_per_gap(self) -> Estimate:
        """Extra monthly downgrade rate per 1.0 relative widening of the Standard/Off-Peak gap."""
        return _scale(self.extra_downgrade, lambda d: d / self.price_change)


def _scale(e: Estimate, f) -> Estimate:
    a, b = sorted((f(e.low), f(e.high)))
    return Estimate(f(e.point), a, b)


_ORDER = [(False, False), (False, True), (True, False), (True, True)]  # (pilot, after)


def _groups(panel: pd.DataFrame, post: pd.Series) -> dict[str, np.ndarray]:
    """Totals for the four groups, in ``_ORDER``, as arrays (a trailing axis of 4)."""
    std = panel[panel["tier"] == "standard"].assign(after=post)
    g = std.groupby(["pilot_centre", "after"])[["members", "joiners", "leavers", "downgrades"]].sum()
    g = g.reindex(pd.MultiIndex.from_tuples(_ORDER))
    return {col: g[col].to_numpy(dtype=float) for col in g.columns}


def _ratio_of_ratios(g: dict[str, np.ndarray], num: str) -> np.ndarray:
    r = g[num] / g["members"]
    c0, c1, t0, t1 = (r[..., i] for i in range(4))
    return (t1 / t0) / (c1 / c0)


def _diff_in_diff(g: dict[str, np.ndarray], num: str) -> np.ndarray:
    r = g[num] / g["members"]
    c0, c1, t0, t1 = (r[..., i] for i in range(4))
    return (t1 - t0) - (c1 - c0)


def _bootstrap(g: dict[str, np.ndarray], rng: np.random.Generator, n: int) -> dict[str, np.ndarray]:
    """Parametric bootstrap of the group totals: binomial events, Poisson joiners."""
    members = np.broadcast_to(g["members"], (n, 4))
    out = {"members": members.astype(float)}
    for col in ("leavers", "downgrades"):
        out[col] = rng.binomial(members.astype(np.int64), g[col] / g["members"]).astype(float)
    out["joiners"] = rng.poisson(np.broadcast_to(g["joiners"], (n, 4))).astype(float)
    return out


def _estimate(point: np.ndarray, draws: np.ndarray) -> Estimate:
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return Estimate(float(point), float(lo), float(hi))


def evaluate(panel: pd.DataFrame, n_boot: int = 4000, seed: int = 7) -> PilotResult:
    rng = np.random.default_rng(seed)
    g = _groups(panel, panel["post"])
    b = _bootstrap(g, rng, n_boot)
    churn = _estimate(_ratio_of_ratios(g, "leavers"), _ratio_of_ratios(b, "leavers"))
    # joiners per member already there, so the size of each group of centres cancels out
    joins = _estimate(_ratio_of_ratios(g, "joiners"), _ratio_of_ratios(b, "joiners"))
    down = _estimate(_diff_in_diff(g, "downgrades"), _diff_in_diff(b, "downgrades"))

    pre = panel[~panel["post"]]
    gp = _groups(pre, pre["month"] >= pd.Period("2024-10", "M"))
    placebo = _estimate(
        _ratio_of_ratios(gp, "leavers"), _ratio_of_ratios(_bootstrap(gp, rng, n_boot), "leavers")
    )

    rate = g["leavers"] / g["members"]
    return PilotResult(
        churn_ratio=churn,
        join_ratio=joins,
        extra_downgrade=down,
        placebo_churn_ratio=placebo,
        churn_before=(float(rate[2]), float(rate[0])),
        churn_after=(float(rate[3]), float(rate[1])),
    )


def naive_before_after(panel: pd.DataFrame) -> float:
    """What a before-and-after at the pilot centres alone would claim (for comparison)."""
    std = panel[(panel["tier"] == "standard") & panel["pilot_centre"]]
    after = std[std["post"]]
    before = std[~std["post"] & (std["month"] >= pd.Period("2024-07", "M"))]
    return float(
        (after["leavers"].sum() / after["members"].sum())
        / (before["leavers"].sum() / before["members"].sum())
    )

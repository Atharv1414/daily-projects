"""Churn drivers: discrete-time hazard rates by segment, with significance tests."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


def account_months(accounts: pd.DataFrame, snapshots: pd.DataFrame) -> pd.DataFrame:
    """One row per account-month at risk, flagged 1 if the account churned at the end of it."""
    last = snapshots.groupby("account_id")["month"].max().rename("last_month")
    am = snapshots[["account_id", "month"]].merge(last, on="account_id").merge(accounts, on="account_id")
    churned_next = am["churn_month"].notna() & (am["month"] == am["last_month"])
    end = snapshots["month"].max()
    am = am[am["month"] < end].copy()  # the final month has no "next month" to observe
    am["churned"] = churned_next.loc[am.index].astype(int)
    return am


def wilson_interval(successes: int, trials: int, z: float = 1.959964) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if trials == 0:
        return (float("nan"), float("nan"))
    p = successes / trials
    denom = 1 + z**2 / trials
    centre = (p + z**2 / (2 * trials)) / denom
    half = z * np.sqrt(p * (1 - p) / trials + z**2 / (4 * trials**2)) / denom
    return (centre - half, centre + half)


def churn_by_segment(am: pd.DataFrame, column: str) -> pd.DataFrame:
    """Monthly churn rate per segment with Wilson 95% CI and the chi-square p-value of the split."""
    g = am.groupby(column)["churned"].agg(account_months="count", churns="sum")
    g["monthly_churn"] = g["churns"] / g["account_months"]
    cis = [wilson_interval(int(c), int(n)) for c, n in zip(g["churns"], g["account_months"], strict=True)]
    g["ci_low"] = [c[0] for c in cis]
    g["ci_high"] = [c[1] for c in cis]
    table = np.column_stack([g["churns"], g["account_months"] - g["churns"]])
    g.attrs["chi2_p_value"] = float(stats.chi2_contingency(table)[1])
    return g.sort_values("monthly_churn", ascending=False)


@dataclass(frozen=True)
class ProportionTest:
    rate_before: float
    rate_after: float
    z: float
    p_value: float


def two_proportion_ztest(x1: int, n1: int, x2: int, n2: int) -> ProportionTest:
    """Two-sided pooled z-test that two proportions are equal."""
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se = np.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se if se > 0 else 0.0
    return ProportionTest(rate_before=p1, rate_after=p2, z=float(z), p_value=float(2 * stats.norm.sf(abs(z))))


def price_rise_effect(am: pd.DataFrame, plan: str, rise_month: str, window: int = 3) -> ProportionTest:
    """Compare a plan's monthly churn in the ``window`` months before vs from a price change."""
    rise = pd.Period(rise_month, freq="M")
    p = am[am["plan"] == plan]
    period = p["month"].dt.to_period("M")
    before = p[(period >= rise - window) & (period < rise)]
    after = p[(period >= rise) & (period < rise + window)]
    return two_proportion_ztest(
        int(before["churned"].sum()), len(before), int(after["churned"].sum()), len(after)
    )

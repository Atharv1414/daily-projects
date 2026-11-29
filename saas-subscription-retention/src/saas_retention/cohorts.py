"""Signup-cohort retention matrices."""

from __future__ import annotations

from typing import Literal

import pandas as pd


def cohort_retention(snapshots: pd.DataFrame, kind: Literal["logo", "revenue"] = "logo") -> pd.DataFrame:
    """Retention by signup cohort (rows) and months since signup (columns).

    ``logo`` gives the share of the cohort's accounts still paying; ``revenue``
    gives cohort MRR as a share of its month-0 MRR (can exceed 1 with expansion).
    Cells not yet observable are NaN, so young cohorts are never shown as churned.
    """
    if kind not in ("logo", "revenue"):
        raise ValueError("kind must be 'logo' or 'revenue'")
    s = snapshots.copy()
    cohort = s.groupby("account_id")["month"].transform("min")
    s["cohort"] = cohort.dt.to_period("M")
    s["age"] = (s["month"].dt.to_period("M") - s["cohort"]).apply(lambda d: d.n)
    if kind == "logo":
        table = s.groupby(["cohort", "age"])["account_id"].nunique().unstack("age")
    else:
        table = s.groupby(["cohort", "age"])["mrr"].sum().unstack("age")
    last = s["month"].dt.to_period("M").max()
    out = table.div(table[0], axis=0)
    for c in out.index:
        observable = (last - c).n
        out.loc[c, out.columns > observable] = float("nan")
        out.loc[c, out.columns <= observable] = out.loc[c, out.columns <= observable].fillna(0.0)
    out.index = out.index.astype(str)
    return out


def average_retention_curve(matrix: pd.DataFrame, min_cohorts: int = 3) -> pd.Series:
    """Cohort-weighted mean retention at each age, where enough cohorts exist."""
    counts = matrix.notna().sum()
    return matrix.mean()[counts >= min_cohorts]

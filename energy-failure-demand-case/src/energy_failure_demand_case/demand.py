"""Value demand, failure demand, and what each reason costs.

Value demand is what the company is there for: moving home, choosing a tariff. Failure demand is
caused by something going wrong or not being done. Any repeat is failure demand, whatever it is
about, because the first contact should have settled it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from . import config as c


def classify(linked: pd.DataFrame) -> pd.DataFrame:
    df = linked.copy()
    failing = df["cause"].map({r.id: r.failure for r in c.REASONS})
    df["kind"] = np.select(
        [df["attempt"] > 1, failing.eq(True), failing.eq(False)],
        ["repeat", "failure", "value"],
        default="unknown",
    )
    return df


@dataclass(frozen=True)
class DemandSummary:
    contacts: int
    problems: int
    shares: dict[str, float]  # of contacts, by kind
    minutes_share: dict[str, float]
    marked_resolved: float  # what advisers ticked at the first contact
    settled_first_time: float  # what customers did next

    @property
    def failure_share(self) -> float:
        """Of the contacts whose cause is known."""
        known = 1 - self.shares.get("unknown", 0.0)
        return (self.shares["failure"] + self.shares["repeat"]) / known


def summarise(df: pd.DataFrame, window_days: int) -> DemandSummary:
    first = df[(df["attempt"] == 1) & df["customer_id"].notna()]
    first = first[first["date"] <= df["date"].max() - pd.Timedelta(days=window_days)]
    length = df.groupby("problem_id").size()
    settled = first["problem_id"].map(length).eq(1)
    minutes = df.groupby("kind")["handle_minutes"].sum() / df["handle_minutes"].sum()
    return DemandSummary(
        contacts=len(df),
        problems=int(df["problem_id"].nunique()),
        shares=(df["kind"].value_counts(normalize=True)).to_dict(),
        minutes_share=minutes.to_dict(),
        marked_resolved=float(first["marked_resolved"].mean()),
        settled_first_time=float(settled.mean()),
    )


def by_cause(df: pd.DataFrame) -> pd.DataFrame:
    """One row per cause: problems, contacts per problem, minutes and long-running problems."""
    known = df[df["cause"] != "unknown"]
    length = known.groupby(["cause", "problem_id"]).size()
    table = pd.DataFrame(
        {
            "problems": length.groupby("cause").size(),
            "contacts": length.groupby("cause").sum(),
            "minutes": known.groupby("cause")["handle_minutes"].sum(),
            "first_minutes": known[known["attempt"] == 1].groupby("cause")["handle_minutes"].mean(),
            "long": length.ge(4).groupby("cause").sum(),
        }
    )
    table["per_problem"] = table["contacts"] / table["problems"]
    # If each contact leaves a share q unsettled and returning, the mean chain is 1 / (1 - q).
    table["return_rate"] = 1 - 1 / table["per_problem"]
    table["failure"] = [c.REASON[i].failure for i in table.index]
    table["label"] = [c.REASON[i].label for i in table.index]
    return table.sort_values("minutes", ascending=False)


@dataclass(frozen=True)
class PilotResult:
    repeat_control: float
    repeat_pilot: float
    ratio: float  # pilot over control
    low: float
    high: float
    p_value: float
    time_ratio: float
    time_low: float
    time_high: float
    pilot_contacts: int
    control_contacts: int


def evaluate_pilot(df: pd.DataFrame, window_days: int) -> PilotResult:
    """Did case ownership cut repeats? Compared team by team, not contact by contact.

    Calls go to whoever is free, so pilot and other teams see the same mix of problems. Teams
    differ from each other, though, and there are only six in the pilot. Treating 100,000 contacts
    as independent would give an interval far too narrow, so each team is one observation.
    """
    last = df["date"].max() - pd.Timedelta(days=window_days)
    first = df[
        (df["attempt"] == 1)
        & df["customer_id"].notna()
        & (df["date"] >= pd.Timestamp(c.PILOT_START))
        & (df["date"] <= last)
    ].copy()
    length = df.groupby("problem_id").size()
    first["came_back"] = first["problem_id"].map(length).gt(1)
    teams = first.groupby("team").agg(
        back=("came_back", "mean"), minutes=("handle_minutes", "mean"), n=("came_back", "size")
    )
    pilot = teams.index.isin(c.PILOT_TEAMS)

    def ratio(column: str) -> tuple[float, float, float, float]:
        logs = np.log(teams[column])
        a, b = logs[pilot], logs[~pilot]
        test = stats.ttest_ind(a, b, equal_var=False)
        interval = test.confidence_interval(0.95)
        gap = a.mean() - b.mean()
        return np.exp(gap), np.exp(interval.low), np.exp(interval.high), test.pvalue

    r, low, high, p = ratio("back")
    t, t_low, t_high, _ = ratio("minutes")
    return PilotResult(
        repeat_control=float(teams.loc[~pilot, "back"].mean()),
        repeat_pilot=float(teams.loc[pilot, "back"].mean()),
        ratio=float(r),
        low=float(low),
        high=float(high),
        p_value=float(p),
        time_ratio=float(t),
        time_low=float(t_low),
        time_high=float(t_high),
        pilot_contacts=int(teams.loc[pilot, "n"].sum()),
        control_contacts=int(teams.loc[~pilot, "n"].sum()),
    )

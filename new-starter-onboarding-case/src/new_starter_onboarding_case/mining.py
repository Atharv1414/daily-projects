"""Process mining on the cleaned event log: case metrics, variants, the directly-follows
graph with waiting times, rework, conformance to the documented process and bottlenecks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import ROLES, TARGET_DAYS

# The documented process: what must happen before the first day, and in what order.
REQUIRED_BEFORE = {
    "Contract signed": ["Contract sent"],
    "Right-to-work check passed": ["Contract signed"],
    "References received": ["References requested"],
    "DBS check cleared": ["DBS check submitted"],
    "First day": ["Right-to-work check passed", "References received", "Payroll set up"],
}
REWORK = {
    "Contract sent": "contract sent again",
    "Right-to-work check rejected": "right-to-work check redone",
    "DBS check returned": "DBS application returned",
    "Start date moved": "start date moved",
}


def case_table(log: pd.DataFrame, hires: pd.DataFrame) -> pd.DataFrame:
    """One row per case: when each milestone happened (days after the offer) and outcomes."""
    offer = log[log["activity"] == "Offer accepted"].groupby("case_id")["timestamp"].min()
    first = log.groupby(["case_id", "activity"])["timestamp"].max().unstack()
    days = first.sub(offer, axis=0).apply(lambda c: c.dt.total_seconds() / 86_400)
    cases = hires.set_index("case_id").join(days, how="inner")
    cases["days_to_start"] = cases.get("First day")
    needs_it = cases["role"].map(lambda r: ROLES[r]["it"])
    started = cases["status"] == "started"

    def by_start(col: str) -> pd.Series:
        return cases[col].le(cases["days_to_start"] + 1e-9) if col in cases else False

    it_ok = (~needs_it) | by_start("IT account created")
    cases["day_one_ready"] = np.where(
        started, by_start("Payroll set up") & by_start("Kit delivered") & it_ok, np.nan
    )
    cases["on_time"] = np.where(started, cases["days_to_start"] <= TARGET_DAYS + 0.5, np.nan)
    rework = log[log["activity"].isin(REWORK)].groupby("case_id")["activity"].count()
    sent = log[log["activity"] == "Contract sent"].groupby("case_id").size()
    cases["rework_events"] = rework.reindex(cases.index, fill_value=0) - sent.reindex(
        cases.index, fill_value=1
    ).clip(upper=1)
    return cases


def variants(log: pd.DataFrame, ignore: tuple[str, ...] = ("Start date moved",)) -> pd.DataFrame:
    """Distinct paths through the process, most common first, with their share of cases."""
    trace = (
        log[~log["activity"].isin(ignore)]
        .groupby("case_id")["activity"]
        .agg(lambda a: " → ".join(a))
    )
    counts = trace.value_counts()
    out = pd.DataFrame({"variant": counts.index, "cases": counts.values})
    out["share"] = out["cases"] / out["cases"].sum()
    out["cumulative"] = out["share"].cumsum()
    return out


def directly_follows(log: pd.DataFrame) -> pd.DataFrame:
    """Each (a → b) step: how often it happens and how long the case waits between them."""
    df = log.sort_values(["case_id", "timestamp"])
    nxt = df.groupby("case_id")[["activity", "timestamp"]].shift(-1)
    pairs = pd.DataFrame(
        {
            "source": df["activity"],
            "target": nxt["activity"],
            "wait_days": (nxt["timestamp"] - df["timestamp"]).dt.total_seconds() / 86_400,
        }
    ).dropna()
    g = pairs.groupby(["source", "target"])["wait_days"]
    dfg = g.agg(count="count", median_days="median", p90_days=lambda s: s.quantile(0.9))
    dfg["total_wait_days"] = g.sum()
    return dfg.reset_index().sort_values("count", ascending=False)


@dataclass(frozen=True)
class Stage:
    name: str
    start: str
    end: str


STAGES = [
    Stage("Contract out and back", "Offer accepted", "Contract signed"),
    Stage("Right-to-work check", "Contract signed", "Right-to-work check passed"),
    Stage("References", "References requested", "References received"),
    Stage("DBS check", "DBS check submitted", "DBS check cleared"),
    Stage("Kit to site", "Kit ordered", "Kit delivered"),
    Stage("IT account", "IT account requested", "IT account created"),
    Stage("Payroll after clearance", "References received", "Payroll set up"),
]


def stage_times(cases: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for s in STAGES:
        if s.start not in cases or s.end not in cases:
            continue
        d = (cases[s.end] - cases[s.start]).dropna()
        d = d[d >= 0]
        rows.append(
            {
                "stage": s.name,
                "cases": len(d),
                "median_days": d.median(),
                "p90_days": d.quantile(0.9),
                "case_days_total": d.sum(),
            }
        )
    return pd.DataFrame(rows).sort_values("case_days_total", ascending=False)


def critical_path(cases: pd.DataFrame) -> pd.Series:
    """Which clearance finished last, and so set the start date, for started cases."""
    gates = [
        "Right-to-work check passed",
        "References received",
        "DBS check cleared",
        "SIA licence verified",
    ]
    started = cases[cases["status"] == "started"]
    last = started[[g for g in gates if g in started]].idxmax(axis=1, skipna=True)
    return last.value_counts(normalize=True)


def conformance(log: pd.DataFrame) -> pd.DataFrame:
    """Per case: does every activity listed in REQUIRED_BEFORE come after its prerequisites?"""
    first = log.groupby(["case_id", "activity"])["timestamp"].min().unstack()
    out = pd.DataFrame(index=first.index)
    ok = pd.Series(True, index=first.index)
    for activity, needs in REQUIRED_BEFORE.items():
        if activity not in first:
            continue
        happened = first[activity].notna()
        for need in needs:
            before = first[need].le(first[activity]) if need in first else False
            breach = happened & ~before
            out[f"{need} before {activity}"] = ~breach
            ok &= ~breach
    out["conforms"] = ok
    return out

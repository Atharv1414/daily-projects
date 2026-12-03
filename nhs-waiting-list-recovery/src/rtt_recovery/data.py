"""Load the reduced RTT tables and derive the national, specialty, ICB and provider views used everywhere else."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TOTAL = "C_999"
WEEKS = 105  # week bins 0..103 and the open-ended "over 104 weeks"
FLOW_COLS = ["waiting", "under_18", "over_52", "over_65", "new_periods", "stops_admitted", "stops_non_admitted"]

# Specialties where UCB's medicines are used (epilepsy, psoriasis and hidradenitis, rheumatoid and axial arthritis).
SPOTLIGHT = {"C_400": "Neurology", "C_330": "Dermatology", "C_410": "Rheumatology"}


@cache
def provider_month() -> pd.DataFrame:
    return pd.read_csv(DATA / "provider_month.csv.gz")


@cache
def national_bins() -> pd.DataFrame:
    return pd.read_csv(DATA / "national_bins.csv.gz")


@cache
def providers() -> pd.DataFrame:
    return pd.read_csv(DATA / "providers.csv")


@cache
def specialties() -> dict[str, str]:
    return dict(pd.read_csv(DATA / "specialties.csv").itertuples(index=False))


def months() -> list[str]:
    return sorted(provider_month()["month"].unique())


def latest() -> str:
    return months()[-1]


def add_rates(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["pct_18"] = df["under_18"] / df["waiting"].where(df["waiting"] > 0)
    df["stops"] = df["stops_admitted"] + df["stops_non_admitted"]
    return df


@cache
def national() -> pd.DataFrame:
    """England by month, with the flow decomposition of each month's change in the list.

    change in list = new clock starts - clock stops - other removals, so other removals (validation, patients
    treated elsewhere or no longer needing care, reporting changes) are what is left over.
    """
    d = provider_month()
    t = d[d["specialty"] == TOTAL].groupby("month")[FLOW_COLS].sum()
    t = add_rates(t)
    t["change"] = t["waiting"].diff()
    t["other_removals"] = t["new_periods"] - t["stops"] - t["change"]
    t["over_18"] = t["waiting"] - t["under_18"]
    return t


def by(level: str, month: str | None = None) -> pd.DataFrame:
    """Waiting list by 'specialty', 'provider' or 'icb' for one month (default the latest)."""
    month = month or latest()
    d = provider_month()
    d = d[d["month"] == month]
    if level == "specialty":
        out = d[d["specialty"] != TOTAL].groupby("specialty")[FLOW_COLS].sum()
        out["name"] = out.index.map(specialties())
    else:
        d = d[d["specialty"] == TOTAL].merge(providers(), on="provider")
        key = "provider" if level == "provider" else "icb"
        out = d.groupby(key)[FLOW_COLS].sum()
        if level == "provider":
            out = out.join(providers().set_index("provider")[["name", "icb", "type"]])
    return add_rates(out)


def bins(month: str, specialty: str = TOTAL) -> np.ndarray:
    """England's list for one month by week waited (a fresh copy each call)."""
    return _bins(month, specialty).copy()


@cache
def _bins(month: str, specialty: str) -> np.ndarray:
    b = national_bins()
    b = b[(b["month"] == month) & (b["specialty"] == specialty)].sort_values("week")
    out = np.zeros(WEEKS)
    out[: len(b)] = b["pathways"].to_numpy(dtype=float)
    return out


def median_weeks(stock: np.ndarray) -> float:
    """Median wait in weeks, interpolated within the weekly bin."""
    c = np.cumsum(stock)
    half = c[-1] / 2
    k = int(np.searchsorted(c, half))
    before = c[k - 1] if k else 0.0
    return k + (half - before) / stock[k]

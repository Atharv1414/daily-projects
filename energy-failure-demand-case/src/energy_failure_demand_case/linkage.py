"""Which contacts are really the same problem coming back?

There is no field for it. Advisers tick "resolved" at the end of the call, and a repeat is often
coded as something else. So repeats are inferred from the customer, the gap and the topic, and
the gap is chosen from the data instead of a round number like 30 days.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as c


@dataclass(frozen=True)
class Window:
    days: int
    background: float  # chance per day of an unrelated contact
    hazard: pd.Series  # chance of another contact, by days since the last


def choose_window(df: pd.DataFrame, longest: int = 90) -> Window:
    """The longest gap at which another contact is more likely a repeat than a coincidence.

    Works on the daily hazard: of the customers who hadn't been back by day d, how many came back
    that day? Early on it is high, because problems return. It then settles at a background rate.
    While the hazard is above twice the background, more than half of the contacts that day are
    there because of the last one. The window ends where that stops being true.
    """
    known = df.dropna(subset=["customer_id"]).sort_values(["customer_id", "started_at"])
    following = known.groupby("customer_id")["date"].shift(-1)
    gap = (following - known["date"]).dt.days
    follow_up = (known["date"].max() - known["date"]).dt.days
    seen = gap.fillna(np.inf)
    # A gap longer than the follow-up can't be observed, so each contact is at risk only until
    # it comes back or the year ends.
    exit_day = np.minimum(seen, follow_up)
    days = np.arange(0, longest + 1)
    came_back = np.array([(gap == d).sum() for d in days])
    at_risk = np.array([(exit_day >= d).sum() for d in days])
    hazard = pd.Series(came_back / at_risk, index=days)
    # Seven-day averages remove the weekend dips.
    smooth = hazard.rolling(7, center=True, min_periods=4).mean()
    background = float(hazard.loc[56:longest].mean())
    settled = smooth[smooth <= 2 * background].index
    settled = settled[settled > 3]
    return Window(int(settled[0]) if len(settled) else 30, background, hazard)


def link(df: pd.DataFrame, window_days: int) -> pd.DataFrame:
    """Adds problem_id, attempt, and the reason of the problem's first informative contact."""
    out = df.sort_values(["customer_id", "started_at", "contact_id"], na_position="last").copy()
    family = out["reason_code"].map({r.id: r.family for r in c.REASONS})
    same_customer = out["customer_id"].notna() & (
        out["customer_id"] == out["customer_id"].shift().where(out["customer_id"].shift().notna())
    )
    gap = (out["date"] - out["date"].shift()).dt.days

    # The family of the problem so far: a vague code inherits it, and doesn't reset it.
    values = family.to_numpy(object)
    joined = (same_customer & (gap <= window_days)).to_numpy()
    starts = np.ones(len(out), dtype=bool)
    current = None
    for i in range(len(out)):
        here = values[i] if isinstance(values[i], str) else None
        if joined[i] and (here is None or current is None or here == current):
            starts[i] = False
            current = current or here
        else:
            current = here
    out["problem_id"] = np.cumsum(starts)
    out["attempt"] = out.groupby("problem_id").cumcount() + 1
    informative = out["reason_code"].where(out["reason_code"].isin(list(c.REASON)))
    out["cause"] = informative.groupby(out["problem_id"]).transform("first").fillna("unknown")
    return out.sort_index()


@dataclass(frozen=True)
class LinkScore:
    precision: float
    recall: float
    repeats_found: int
    repeats_true: int


def score(linked: pd.DataFrame, raw: pd.DataFrame) -> LinkScore:
    """Compares inferred repeats with the planted truth. Only possible on synthetic data."""
    truth = raw.drop_duplicates("contact_id").set_index("contact_id")["problem"]
    df = linked.sort_values(["customer_id", "started_at", "contact_id"]).copy()
    df["truth"] = df["contact_id"].map(truth)
    df["really"] = df.sort_values("started_at").groupby("truth").cumcount() > 0
    # Right if it was called a repeat and the problem it was joined to is the real one.
    first = df.sort_values("started_at").groupby("problem_id")["truth"].transform("first")
    found = df["attempt"] > 1
    right = found & first.reindex(df.index).eq(df["truth"])
    return LinkScore(
        precision=float(right.sum() / max(1, found.sum())),
        recall=float(right.sum() / max(1, df["really"].sum())),
        repeats_found=int(found.sum()),
        repeats_true=int(df["really"].sum()),
    )

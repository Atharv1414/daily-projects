"""Kaplan-Meier survival and the log-rank test, written out from first principles."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


def tenure_table(accounts: pd.DataFrame, end: pd.Timestamp) -> pd.DataFrame:
    """Months of tenure per account and whether churn was observed (right-censored otherwise)."""
    t = accounts.copy()
    sign = t["signup_month"].dt.to_period("M")
    stop = t["churn_month"].fillna(end + pd.offsets.MonthBegin(1)).dt.to_period("M")
    t["duration"] = [(b - a).n for a, b in zip(sign, stop, strict=True)]
    t["event"] = t["churn_month"].notna().astype(int)
    return t


def kaplan_meier(durations: np.ndarray, events: np.ndarray) -> pd.DataFrame:
    """Kaplan-Meier estimator with Greenwood standard errors.

    Returns a table indexed by event time with ``at_risk``, ``events``,
    ``survival`` and 95% log-log confidence bounds.
    """
    durations = np.asarray(durations)
    events = np.asarray(events).astype(bool)
    if len(durations) != len(events):
        raise ValueError("durations and events must be the same length")
    times = np.unique(durations[events])
    rows, s, var_sum = [], 1.0, 0.0
    for t in times:
        n = int((durations >= t).sum())
        d = int(((durations == t) & events).sum())
        s *= 1 - d / n
        if n > d:
            var_sum += d / (n * (n - d))
        se_log = np.sqrt(var_sum) / abs(np.log(s)) if 0 < s < 1 else 0.0
        z = 1.959964
        lo = s ** np.exp(z * se_log) if 0 < s < 1 else s
        hi = s ** np.exp(-z * se_log) if 0 < s < 1 else s
        rows.append({"time": int(t), "at_risk": n, "events": d, "survival": s, "ci_low": lo, "ci_high": hi})
    return pd.DataFrame(rows).set_index("time")


def survival_at(km: pd.DataFrame, t: int) -> float:
    """Survival probability at time ``t`` (step function, 1.0 before the first event)."""
    earlier = km[km.index <= t]
    return 1.0 if earlier.empty else float(earlier["survival"].iloc[-1])


def median_survival(km: pd.DataFrame) -> float:
    """First time survival drops to 0.5 or below; ``inf`` if never reached."""
    below = km[km["survival"] <= 0.5]
    return float(below.index[0]) if not below.empty else float("inf")


@dataclass(frozen=True)
class LogRankResult:
    statistic: float
    p_value: float
    dof: int


def logrank_test(durations: np.ndarray, events: np.ndarray, groups: np.ndarray) -> LogRankResult:
    """k-sample log-rank test that survival curves are equal across groups."""
    durations, events, groups = np.asarray(durations), np.asarray(events).astype(bool), np.asarray(groups)
    labels = np.unique(groups)
    k = len(labels)
    if k < 2:
        raise ValueError("need at least two groups")
    o_minus_e = np.zeros(k)
    cov = np.zeros((k, k))
    for t in np.unique(durations[events]):
        at_risk = durations >= t
        n = at_risk.sum()
        d = (events & (durations == t)).sum()
        n_g = np.array([(at_risk & (groups == g)).sum() for g in labels])
        d_g = np.array([(events & (durations == t) & (groups == g)).sum() for g in labels])
        o_minus_e += d_g - d * n_g / n
        if n > 1:
            f = d * (n - d) / (n * n * (n - 1))
            cov += f * (np.diag(n_g * n) - np.outer(n_g, n_g))
    v = o_minus_e[:-1]
    stat = float(v @ np.linalg.solve(cov[:-1, :-1], v))
    return LogRankResult(statistic=stat, p_value=float(stats.chi2.sf(stat, k - 1)), dof=k - 1)

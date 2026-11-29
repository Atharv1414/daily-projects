"""Revenue metrics: MRR movement waterfall, NRR/GRR and logo churn."""

from __future__ import annotations

import pandas as pd


def mrr_matrix(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Account x month MRR matrix, zero where the account was not paying."""
    return snapshots.assign(mrr=snapshots["mrr"].astype(float)).pivot_table(
        index="account_id", columns="month", values="mrr", aggfunc="sum", fill_value=0.0
    )


def mrr_movements(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Classify month-on-month MRR change into the standard SaaS buckets.

    Returns one row per month with ``opening``, ``new``, ``reactivation``,
    ``expansion``, ``contraction``, ``churn`` and ``closing`` MRR, where
    ``opening + new + reactivation + expansion - contraction - churn == closing``.
    """
    m = mrr_matrix(snapshots)
    months = list(m.columns)
    first_seen = (m > 0).idxmax(axis=1)
    rows = []
    for prev, cur in zip(months[:-1], months[1:], strict=True):
        p, c = m[prev], m[cur]
        starts = (p == 0) & (c > 0)
        is_first = first_seen == cur
        rows.append(
            {
                "month": cur,
                "opening": p.sum(),
                "new": c[starts & is_first].sum(),
                "reactivation": c[starts & ~is_first].sum(),
                "expansion": (c - p)[(p > 0) & (c > p)].sum(),
                "contraction": (p - c)[(c > 0) & (c < p)].sum(),
                "churn": p[(p > 0) & (c == 0)].sum(),
                "closing": c.sum(),
                "opening_logos": int((p > 0).sum()),
                "churned_logos": int(((p > 0) & (c == 0)).sum()),
            }
        )
    out = pd.DataFrame(rows).set_index("month")
    out["logo_churn_rate"] = out["churned_logos"] / out["opening_logos"].where(out["opening_logos"] > 0)
    return out


def revenue_retention(snapshots: pd.DataFrame, lookback: int = 12) -> pd.DataFrame:
    """Trailing net (NRR) and gross (GRR) revenue retention.

    For each month ``t`` the base is every account paying in ``t - lookback``.
    NRR = their MRR in ``t`` / base MRR (expansion counts). GRR caps each account
    at its base MRR, so it can only fall.
    """
    m = mrr_matrix(snapshots)
    months = list(m.columns)
    rows = []
    for i in range(lookback, len(months)):
        base_m, cur_m = months[i - lookback], months[i]
        base = m[base_m][m[base_m] > 0]
        cur = m.loc[base.index, cur_m]
        rows.append(
            {
                "month": cur_m,
                "base_accounts": len(base),
                "nrr": cur.sum() / base.sum(),
                "grr": cur.clip(upper=base).sum() / base.sum(),
            }
        )
    return pd.DataFrame(rows).set_index("month")

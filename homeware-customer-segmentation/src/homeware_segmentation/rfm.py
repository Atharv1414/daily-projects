"""RFM scoring, segment naming, revenue concentration and a forward hold-out test.

RFM = Recency (days since last order), Frequency (distinct orders) and
Monetary (net revenue after returns). Each is scored 1-5 by quintile, and the
R and F scores map to eleven named segments using the widely used RF grid.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from homeware_segmentation.cleaning import customer_net_revenue

# Ordered (R score pattern, F score pattern) -> segment. First match wins.
SEGMENT_MAP: list[tuple[str, str]] = [
    (r"[1-2][1-2]", "Hibernating"),
    (r"[1-2][3-4]", "At Risk"),
    (r"[1-2]5", "Can't Lose Them"),
    (r"3[1-2]", "About to Sleep"),
    (r"33", "Need Attention"),
    (r"[3-4][4-5]", "Loyal Customers"),
    (r"41", "Promising"),
    (r"51", "New Customers"),
    (r"[4-5][2-3]", "Potential Loyalists"),
    (r"5[4-5]", "Champions"),
]

# Display order: most valuable / most urgent first.
SEGMENT_ORDER = [
    "Champions",
    "Loyal Customers",
    "Potential Loyalists",
    "New Customers",
    "Promising",
    "Need Attention",
    "About to Sleep",
    "Can't Lose Them",
    "At Risk",
    "Hibernating",
]

SEGMENT_ACTIONS = {
    "Champions": "Reward and recruit as advocates; early access to new ranges, no discounting needed",
    "Loyal Customers": "Cross-sell complementary categories; loyalty tier",
    "Potential Loyalists": "Second-to-third order nudges; bundle offers",
    "New Customers": "Onboarding series; care guides for what they bought",
    "Promising": "Free-delivery threshold reminder to build frequency",
    "Need Attention": "Personalised recommendations from basket rules",
    "About to Sleep": "Time-limited incentive before they lapse",
    "Can't Lose Them": "Win-back call or high-value voucher; ask what went wrong",
    "At Risk": "Win-back email series with personalised offers",
    "Hibernating": "Low-cost seasonal reactivation only; suppress from paid media",
}


def rfm_table(sales: pd.DataFrame, returns: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Recency, frequency and monetary value per customer as at ``as_of``.

    Only activity strictly before ``as_of`` is counted.
    """
    sales = sales[sales["invoice_date"] < as_of]
    returns = returns[returns["invoice_date"] < as_of]
    if sales.empty:
        return pd.DataFrame(columns=["recency_days", "frequency", "monetary"])
    grouped = sales.groupby("customer_id")
    last = grouped["invoice_date"].max()
    table = pd.DataFrame(
        {
            "recency_days": (as_of.normalize() - last.dt.normalize()).dt.days,
            "frequency": grouped["invoice_no"].nunique(),
            "monetary": customer_net_revenue(sales, returns).round(2),
        }
    )
    table.index.name = "customer_id"
    return table


def quintile_score(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Score values 1-5 by quintile of their rank.

    Ties are broken by order of appearance (``rank(method="first")``) so that
    heavily tied measures such as frequency still split into five groups; this
    is the standard approach and is documented in the README.
    """
    ranks = values.rank(method="first", ascending=higher_is_better)
    scores = np.ceil(ranks / len(values) * 5).clip(1, 5).astype(int)
    return pd.Series(scores, index=values.index)


def score_rfm(table: pd.DataFrame) -> pd.DataFrame:
    """Add R, F, M scores, the RFM cell code and the named segment."""
    out = table.copy()
    out["r_score"] = quintile_score(out["recency_days"], higher_is_better=False)
    out["f_score"] = quintile_score(out["frequency"])
    out["m_score"] = quintile_score(out["monetary"])
    out["rfm_cell"] = out["r_score"].astype(str) + out["f_score"].astype(str) + out["m_score"].astype(str)
    out["segment"] = [segment_for(r, f) for r, f in zip(out["r_score"], out["f_score"], strict=True)]
    return out


def segment_for(r_score: int, f_score: int) -> str:
    """Map an (R, F) score pair to its segment name."""
    key = f"{r_score}{f_score}"
    for pattern, name in SEGMENT_MAP:
        if re.fullmatch(pattern, key):
            return name
    raise ValueError(f"no segment for R={r_score}, F={f_score}")


def segment_summary(scored: pd.DataFrame) -> pd.DataFrame:
    """Customers, revenue share and average RFM per segment, in display order."""
    total_customers = len(scored)
    total_revenue = scored["monetary"].sum()
    summary = scored.groupby("segment").agg(
        customers=("monetary", "size"),
        revenue=("monetary", "sum"),
        avg_recency_days=("recency_days", "mean"),
        avg_frequency=("frequency", "mean"),
        avg_monetary=("monetary", "mean"),
    )
    summary["customer_share"] = summary["customers"] / total_customers
    summary["revenue_share"] = summary["revenue"] / total_revenue if total_revenue else 0.0
    summary["action"] = summary.index.map(SEGMENT_ACTIONS)
    order = [s for s in SEGMENT_ORDER if s in summary.index]
    return summary.loc[order].round(
        {"revenue": 2, "avg_recency_days": 1, "avg_frequency": 2, "avg_monetary": 2}
    )


def revenue_concentration(monetary: pd.Series) -> dict[str, float]:
    """Pareto share and Gini coefficient of customer revenue.

    Returns:
        ``top_10_share``, ``top_20_share`` (share of revenue from the top 10%/20%
        of customers) and ``gini`` (0 = everyone spends the same, 1 = one
        customer has all the revenue).
    """
    values = np.sort(monetary.to_numpy(dtype=float))[::-1]
    total = values.sum()
    n = len(values)
    if n == 0 or total == 0:
        return {"top_10_share": 0.0, "top_20_share": 0.0, "gini": 0.0}
    cum = np.cumsum(values) / total

    def top_share(frac: float) -> float:
        k = max(1, int(round(n * frac)))
        return float(cum[k - 1])

    ascending = values[::-1]
    index = np.arange(1, n + 1)
    gini = float((2 * np.sum(index * ascending)) / (n * total) - (n + 1) / n)
    return {"top_10_share": top_share(0.10), "top_20_share": top_share(0.20), "gini": gini}


def lorenz_curve(monetary: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Cumulative share of customers (x, top spenders first) vs cumulative share of revenue (y)."""
    values = np.sort(monetary.to_numpy(dtype=float))[::-1]
    x = np.concatenate([[0.0], np.arange(1, len(values) + 1) / len(values)])
    y = np.concatenate([[0.0], np.cumsum(values) / values.sum()])
    return x, y


def holdout_evaluation(
    sales: pd.DataFrame, returns: pd.DataFrame, cutoff: pd.Timestamp, horizon_days: int = 90
) -> pd.DataFrame:
    """Test whether segments predict behaviour they have not seen.

    Segments are built from activity *before* ``cutoff`` only; each segment is
    then scored on what its customers did in the next ``horizon_days``.

    Returns:
        One row per segment: customers, share who ordered again, average
        hold-out revenue per customer and the repurchase rate relative to the
        base rate (``lift``).
    """
    scored = score_rfm(rfm_table(sales, returns, cutoff))
    end = cutoff + pd.Timedelta(days=horizon_days)
    future = sales[(sales["invoice_date"] >= cutoff) & (sales["invoice_date"] < end)]
    future_rev = future.groupby("customer_id")["line_value"].sum()
    scored["repurchased"] = scored.index.isin(future_rev.index)
    scored["holdout_revenue"] = future_rev.reindex(scored.index, fill_value=0.0)
    base = scored["repurchased"].mean()
    result = scored.groupby("segment").agg(
        customers=("repurchased", "size"),
        repurchase_rate=("repurchased", "mean"),
        holdout_revenue_per_customer=("holdout_revenue", "mean"),
    )
    result["lift"] = result["repurchase_rate"] / base if base else np.nan
    order = [s for s in SEGMENT_ORDER if s in result.index]
    result = result.loc[order]
    result.attrs["base_rate"] = float(base)
    result.attrs["cutoff"] = cutoff.date().isoformat()
    result.attrs["horizon_days"] = horizon_days
    return result

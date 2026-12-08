"""From expected claims cost to the price a customer sees, and what a new tariff would do to
the existing book."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Loadings, PricingError


def technical_premium(pure_premium: np.ndarray, loadings: Loadings) -> np.ndarray:
    """(claims cost + expenses) grossed up for commission and profit, then IPT on top."""
    share = 1 - loadings.commission_rate - loadings.profit_margin
    if share <= 0:
        raise PricingError("commission and profit leave nothing to pay claims")
    pure = np.asarray(pure_premium, dtype=float)
    if (pure < 0).any():
        raise PricingError("pure premium cannot be negative")
    return (pure + loadings.expense_per_policy) / share * (1 + loadings.ipt_rate)


DISLOCATION_BANDS = [-np.inf, -0.25, -0.10, -0.02, 0.02, 0.10, 0.25, np.inf]
DISLOCATION_LABELS = [
    "< -25%",
    "-25% to -10%",
    "-10% to -2%",
    "within 2%",
    "+2% to +10%",
    "+10% to +25%",
    "> +25%",
]


def dislocation(current: np.ndarray, proposed: np.ndarray) -> pd.DataFrame:
    """How many customers would see each size of price change moving to the new tariff."""
    change = np.asarray(proposed, float) / np.asarray(current, float) - 1
    bands = pd.cut(change, DISLOCATION_BANDS, labels=DISLOCATION_LABELS)
    out = pd.Series(bands).value_counts().reindex(DISLOCATION_LABELS).fillna(0).astype(int)
    return pd.DataFrame(
        {
            "price_change": out.index,
            "policies": out.to_numpy(),
            "share_pct": np.round(100 * out.to_numpy() / len(change), 1),
        }
    )


def mispricing_by_segment(
    df: pd.DataFrame, current_pure: np.ndarray, segment: str, loss_column: str
) -> pd.DataFrame:
    """Actual claims cost against what today's prices allow for, by segment. A/E above 1 means
    the segment is under-priced (a cross-subsidy from the rest of the book)."""
    frame = df.assign(_expected=current_pure * df["exposure"].to_numpy())
    grouped = frame.groupby(segment, observed=True).agg(
        policies=("policy_id", "size"),
        exposure=("exposure", "sum"),
        actual=(loss_column, "sum"),
        expected=("_expected", "sum"),
    )
    grouped["actual_to_expected"] = grouped["actual"] / grouped["expected"]
    return grouped.reset_index()

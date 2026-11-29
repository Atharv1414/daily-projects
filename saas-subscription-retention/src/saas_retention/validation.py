"""Data-quality checks run before any metric is calculated."""

from __future__ import annotations

import pandas as pd

ACCOUNT_COLUMNS = {
    "account_id",
    "signup_month",
    "plan",
    "billing",
    "channel",
    "region",
    "onboarding_completed",
    "churn_month",
}
SNAPSHOT_COLUMNS = {"account_id", "month", "plan", "seats", "mrr"}


class DataQualityError(ValueError):
    """Raised when input tables break a data contract."""


def validate(accounts: pd.DataFrame, snapshots: pd.DataFrame) -> None:
    """Raise :class:`DataQualityError` listing every broken rule."""
    problems: list[str] = []
    missing_a = ACCOUNT_COLUMNS - set(accounts.columns)
    missing_s = SNAPSHOT_COLUMNS - set(snapshots.columns)
    if missing_a:
        problems.append(f"accounts missing columns: {sorted(missing_a)}")
    if missing_s:
        problems.append(f"snapshots missing columns: {sorted(missing_s)}")
    if problems:
        raise DataQualityError("; ".join(problems))

    if accounts["account_id"].duplicated().any():
        problems.append("duplicate account_id in accounts")
    if snapshots.duplicated(["account_id", "month"]).any():
        problems.append("duplicate account-month in snapshots")
    if (snapshots["mrr"] < 0).any():
        problems.append("negative MRR")
    if (snapshots["seats"] < 1).any():
        problems.append("seats below 1")
    unknown = set(snapshots["account_id"]) - set(accounts["account_id"])
    if unknown:
        problems.append(f"{len(unknown)} snapshot accounts not in accounts table")
    churned = accounts.dropna(subset=["churn_month"])
    if (churned["churn_month"] <= churned["signup_month"]).any():
        problems.append("churn_month on or before signup_month")
    if problems:
        raise DataQualityError("; ".join(problems))

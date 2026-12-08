"""Validation and cleaning, with a log of every rule and how many rows it touched.

Rules are applied in a fixed order and each one records itself, so the cleaning log in the
report is produced by the code that did the work, not written separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import DataValidationError, Settings

REQUIRED_POLICY_COLUMNS = {
    "policy_id",
    "policyholder_id",
    "policy_year",
    "exposure",
    "driver_age",
    "licence_years",
    "ncd_years",
    "vehicle_group",
    "vehicle_age",
    "vehicle_value",
    "annual_mileage",
    "region",
    "cover",
    "voluntary_excess",
    "payment",
    "telematics",
    "current_premium",
}
REQUIRED_CLAIM_COLUMNS = {"claim_id", "policy_id", "claim_date", "claim_type", "incurred"}


@dataclass
class CleaningLog:
    entries: list[tuple[str, int]] = field(default_factory=list)

    def record(self, rule: str, rows: int) -> None:
        self.entries.append((rule, int(rows)))

    def as_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.entries, columns=["rule", "rows_affected"])


@dataclass(frozen=True)
class ModellingData:
    """One row per policy-year with claim counts and costs attached."""

    frame: pd.DataFrame
    log: CleaningLog
    large_loss_loading: float  # pure premium per exposure-year above the cap


def _check_columns(df: pd.DataFrame, required: set[str], name: str) -> None:
    missing = required - set(df.columns)
    if missing:
        raise DataValidationError(f"{name} is missing columns: {sorted(missing)}")


def clean_policies(policies: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    _check_columns(policies, REQUIRED_POLICY_COLUMNS, "policies")
    df = policies.copy()

    before = len(df)
    df = df.drop_duplicates(subset="policy_id", keep="first")
    log.record("drop duplicated policy rows (migration)", before - len(df))

    bad = (df["exposure"] <= 0) | (df["exposure"] > 1)
    log.record("drop impossible exposure (<= 0 or > 1 year)", bad.sum())
    df = df[~bad]

    # Values keyed in pence: more than 20x the median for the same vehicle group.
    group_median = df.groupby("vehicle_group")["vehicle_value"].transform("median")
    pence = df["vehicle_value"] > 20 * group_median
    log.record("vehicle value keyed in pence, divided by 100", pence.sum())
    df.loc[pence, "vehicle_value"] = df.loc[pence, "vehicle_value"] / 100

    missing = df["annual_mileage"].isna()
    df["mileage_imputed"] = missing
    fill = df.groupby(["region", pd.cut(df["driver_age"], [16, 25, 40, 60, 120])], observed=True)[
        "annual_mileage"
    ].transform("median")
    df.loc[missing, "annual_mileage"] = fill[missing].fillna(df["annual_mileage"].median())
    log.record("impute missing mileage (median by region and age band)", missing.sum())

    if df["driver_age"].lt(17).any():
        raise DataValidationError("drivers under 17 cannot be insured")
    return df.reset_index(drop=True)


def clean_claims(claims: pd.DataFrame, policies: pd.DataFrame, log: CleaningLog) -> pd.DataFrame:
    _check_columns(claims, REQUIRED_CLAIM_COLUMNS, "claims")
    df = claims.copy()

    before = len(df)
    df = df.drop_duplicates(subset="claim_id", keep="first")
    log.record("drop duplicated claim rows", before - len(df))

    known = df["policy_id"].isin(policies["policy_id"])
    log.record("drop claims on unknown or removed policies", (~known).sum())
    df = df[known]

    years = df["policy_id"].map(policies.set_index("policy_id")["policy_year"])
    outside = df["claim_date"].dt.year != years
    log.record("drop claims dated outside the policy year", outside.sum())
    df = df[~outside]

    nil = df["incurred"] <= 0
    log.record("exclude nil (withdrawn) claims from frequency and severity", nil.sum())
    return df[~nil].reset_index(drop=True)


def build_modelling_data(
    policies: pd.DataFrame, claims: pd.DataFrame, settings: Settings
) -> ModellingData:
    """Cleans both tables and attaches claim count and capped cost to each policy-year."""
    log = CleaningLog()
    pol = clean_policies(policies, log)
    clm = clean_claims(claims, pol, log)

    capped = clm["incurred"].clip(upper=settings.large_loss_cap)
    excess = (clm["incurred"] - capped).sum()
    log.record(
        f"cap large losses at £{settings.large_loss_cap:,.0f}",
        (clm["incurred"] > settings.large_loss_cap).sum(),
    )

    per_policy = (
        clm.assign(capped=capped)
        .groupby("policy_id")
        .agg(
            claim_count=("claim_id", "size"),
            incurred=("incurred", "sum"),
            incurred_capped=("capped", "sum"),
        )
    )
    frame = pol.merge(per_policy, left_on="policy_id", right_index=True, how="left")
    for col in ("claim_count", "incurred", "incurred_capped"):
        frame[col] = frame[col].fillna(0)
    frame["claim_count"] = frame["claim_count"].astype(int)
    loading = float(excess / frame["exposure"].sum())
    if not np.isfinite(loading):
        raise DataValidationError("no exposure left after cleaning")
    return ModellingData(frame=frame, log=log, large_loss_loading=loading)

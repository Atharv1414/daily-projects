"""From CRM export to analysis table, with a log of every change and checks on the experiment."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from retention_uplift.generator import PAYMENTS, REGIONS

NUMERIC = [
    "tenure_months",
    "age",
    "speed_mbps",
    "monthly_price",
    "price_rise_pct",
    "rival_fibre",
    "usage_gb",
    "faults_90d",
    "calls_90d",
    "days_to_contract_end",
    "auto_renewals",
    "address_change_enquiry",
    "visited_prices_page",
]
CATEGORICAL = {"region": REGIONS, "payment_method": PAYMENTS}
TREATMENT = "offered"
OUTCOME = "stayed_90d"
# Written after the offer was made. Using any of these would be using the future.
AFTER_TREATMENT = ("call_outcome",)


class DataError(ValueError):
    """The export cannot be used as it is."""


@dataclass
class CleaningLog:
    steps: list[dict[str, object]] = field(default_factory=list)

    def add(self, what: str, rows: int, action: str) -> None:
        self.steps.append({"check": what, "rows": int(rows), "action": action})

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.steps, columns=["check", "rows", "action"])


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    required = ["customer_id", *NUMERIC, *CATEGORICAL, TREATMENT, OUTCOME]
    missing = [c for c in required if c not in raw.columns]
    if missing:
        raise DataError(f"columns missing from the export: {', '.join(missing)}")
    log = CleaningLog()
    df = raw.drop(columns=[c for c in AFTER_TREATMENT if c in raw.columns])
    log.add(
        "columns recorded after the offer", len(raw.columns) - len(df.columns), "columns dropped"
    )

    before = len(df)
    df = df.drop_duplicates()
    log.add("exact repeats of a row", before - len(df), "dropped")
    clashes = df["customer_id"].duplicated(keep=False)
    if clashes.any():
        raise DataError(f"{clashes.sum()} rows share a customer id but disagree")

    for column, allowed in CATEGORICAL.items():
        lookup = {a.lower(): a for a in allowed}
        tidy = df[column].str.strip().str.lower().map(lookup)
        if tidy.isna().any():
            unknown = sorted(df.loc[tidy.isna(), column].astype(str).unique())
            raise DataError(f"unknown {column}: {', '.join(unknown[:5])}")
        log.add(f"{column} spelled differently", (tidy != df[column]).sum(), "standardised")
        df[column] = tidy

    pence = df["monthly_price"] > 500
    df["monthly_price"] = df["monthly_price"].where(~pence, df["monthly_price"] / 100)
    log.add("price in pence", pence.sum(), "divided by 100")
    bad_age = df["age"].notna() & ~df["age"].between(16, 110)
    df["age"] = df["age"].where(~bad_age)
    log.add("impossible age", bad_age.sum(), "set to missing")
    for column in ("age", "usage_gb"):
        log.add(f"{column} missing", df[column].isna().sum(), "left missing, the models handle it")
    for column in (TREATMENT, OUTCOME):
        if not df[column].isin([0, 1]).all():
            raise DataError(f"{column} must be 0 or 1")
    return df.sort_values("customer_id", ignore_index=True), log


def features(df: pd.DataFrame) -> pd.DataFrame:
    """Model inputs, all known before the offer. Column order is fixed."""
    parts = [df[NUMERIC].astype(float)]
    for column, allowed in CATEGORICAL.items():
        for value in allowed:
            parts.append((df[column] == value).astype(float).rename(f"{column}={value}"))
    return pd.concat(parts, axis=1)


@dataclass(frozen=True)
class ExperimentCheck:
    offered: int
    control: int
    split_p_value: float
    largest_imbalance: float
    worst_feature: str

    @property
    def imbalance_limit(self) -> float:
        """0.05, or four standard errors in a small pilot, where chance alone can exceed that."""
        return max(0.05, 4 * (1 / self.offered + 1 / self.control) ** 0.5)

    @property
    def ok(self) -> bool:
        return self.split_p_value > 0.001 and self.largest_imbalance < self.imbalance_limit


def check_experiment(df: pd.DataFrame, expected_share: float = 0.5) -> ExperimentCheck:
    """Was the split really random? A broken split makes every later number wrong.

    Imbalance is the standardised mean difference: the gap between the groups in standard
    deviations. Unlike a p-value it does not grow with the sample.
    """
    t = df[TREATMENT].to_numpy() == 1
    n = len(df)
    split = stats.binomtest(int(t.sum()), n, expected_share)
    x = features(df)
    a, b = x[t], x[~t]
    spread = np.sqrt((a.var() + b.var()) / 2).replace(0, np.nan)
    gaps = ((a.mean() - b.mean()).abs() / spread).fillna(0)
    return ExperimentCheck(
        offered=int(t.sum()),
        control=int((~t).sum()),
        split_p_value=float(split.pvalue),
        largest_imbalance=float(gaps.max()),
        worst_feature=str(gaps.idxmax()),
    )


def split(
    df: pd.DataFrame, validation_share: float, test_share: float, seed: int
) -> dict[str, pd.DataFrame]:
    """Train, validation and test, each with the same mix of offer and outcome."""
    rng = np.random.default_rng(seed)
    part = np.empty(len(df), dtype=object)
    for _, rows in df.groupby([TREATMENT, OUTCOME]).indices.items():
        order = rng.permutation(rows)
        n_test = round(len(rows) * test_share)
        n_val = round(len(rows) * validation_share)
        part[order[:n_test]] = "test"
        part[order[n_test : n_test + n_val]] = "validation"
        part[order[n_test + n_val :]] = "train"
    return {
        name: df[part == name].reset_index(drop=True) for name in ("train", "validation", "test")
    }

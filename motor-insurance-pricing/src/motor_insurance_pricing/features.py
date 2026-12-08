"""Feature engineering and the leakage-safe split.

Two feature views of the same data:
  * GLM view: the shapes an actuary would build by hand (age bands that follow the U-shaped
    risk curve, log mileage, banded vehicle group), one-hot encoded so each level gets a
    readable relativity;
  * tree view: raw numbers and ordinal codes; boosting finds its own shapes and interactions.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from .config import Settings

AGE_BANDS = [16, 20, 24, 29, 39, 49, 59, 69, 120]
AGE_LABELS = ["17-20", "21-24", "25-29", "30-39", "40-49", "50-59", "60-69", "70+"]
VEHICLE_GROUP_BANDS = [0, 10, 20, 30, 40, 50]

CATEGORICAL = ["region", "cover", "payment"]
NUMERIC_TREE = [
    "driver_age",
    "licence_years",
    "ncd_years",
    "vehicle_group",
    "vehicle_age",
    "vehicle_value",
    "annual_mileage",
    "voluntary_excess",
    "telematics",
]


def add_rating_factors(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["age_band"] = pd.cut(out["driver_age"], AGE_BANDS, labels=AGE_LABELS).astype(str)
    out["vehicle_group_band"] = pd.cut(
        out["vehicle_group"],
        VEHICLE_GROUP_BANDS,
        labels=["1-10", "11-20", "21-30", "31-40", "41-50"],
    ).astype(str)
    out["log_mileage"] = np.log(out["annual_mileage"].clip(lower=500))
    out["log_vehicle_value"] = np.log(out["vehicle_value"].clip(lower=500))
    out["old_vehicle"] = (out["vehicle_age"] > 10).astype(int)
    out["telematics"] = out["telematics"].astype(int)
    return out


def glm_transformer() -> ColumnTransformer:
    return ColumnTransformer(
        [
            (
                "bands",
                # Base levels are the most common ones, so every relativity reads as
                # "compared with a typical customer".
                OneHotEncoder(
                    drop=["40-49", "21-30", "South East", "comprehensive", "annual"],
                    handle_unknown="ignore",
                    sparse_output=False,
                ),
                ["age_band", "vehicle_group_band", "region", "cover", "payment"],
            ),
            (
                "numeric",
                StandardScaler(),
                [
                    "ncd_years",
                    "log_mileage",
                    "voluntary_excess",
                    "telematics",
                    "old_vehicle",
                    "log_vehicle_value",
                ],
            ),
        ],
        verbose_feature_names_out=False,
    )


def tree_transformer() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("numeric", "passthrough", NUMERIC_TREE),
            (
                "categorical",
                OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
                CATEGORICAL,
            ),
        ],
        verbose_feature_names_out=False,
    )


@dataclass(frozen=True)
class Split:
    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame

    def describe(self) -> pd.DataFrame:
        rows = []
        for name, part in (
            ("train", self.train),
            ("validation", self.validation),
            ("test", self.test),
        ):
            rows.append(
                {
                    "split": name,
                    "years": ", ".join(str(y) for y in sorted(part["policy_year"].unique())),
                    "policies": len(part),
                    "exposure_years": round(part["exposure"].sum(), 1),
                    "claims": int(part["claim_count"].sum()),
                }
            )
        return pd.DataFrame(rows)


def temporal_split(df: pd.DataFrame, settings: Settings) -> Split:
    """Fit on earlier years, tune on the next, report on the last: the way the model will be
    used (priced today, judged on next year's claims). A random split would put the same
    customer's renewals on both sides and reward memorising them."""
    return Split(
        train=df[df["policy_year"].isin(settings.train_years)].reset_index(drop=True),
        validation=df[df["policy_year"] == settings.validation_year].reset_index(drop=True),
        test=df[df["policy_year"] == settings.test_year].reset_index(drop=True),
    )


def random_split_leakage(df: pd.DataFrame, seed: int) -> float:
    """Share of test policies whose policyholder also appears in training under a naive 80/20
    random split: the leakage the temporal split avoids."""
    rng = np.random.default_rng(seed)
    is_test = rng.random(len(df)) < 0.2
    train_holders = set(df.loc[~is_test, "policyholder_id"])
    return float(df.loc[is_test, "policyholder_id"].isin(train_holders).mean())

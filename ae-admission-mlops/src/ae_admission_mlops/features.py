"""Feature definitions and the preprocessing pipeline.

Everything here is fitted on training rows only (inside the sklearn Pipeline), so imputation
medians and category levels never leak from the evaluation month.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

NUMERIC = ["age", "news2", "imd_decile", "prior_attendances_12m", "hour"]
CATEGORICAL = ["sex", "arrival_mode", "triage_category", "complaint_group", "is_weekend"]
BINARY = ["care_home"]
FEATURES = NUMERIC + CATEGORICAL + BINARY
TARGET = "admitted"


def add_derived(frame: pd.DataFrame) -> pd.DataFrame:
    """Columns derived from the raw extract that are available at triage time."""
    out = frame.copy()
    arrival = pd.to_datetime(out["arrival_at"])
    out["hour"] = arrival.dt.hour.astype(float)
    out["is_weekend"] = np.where(arrival.dt.day_of_week >= 5, "weekend", "weekday")
    out["triage_category"] = out["triage_category"].astype(int).astype(str)
    out["care_home"] = out["care_home"].astype(float)
    return out


def preprocessor(scale_numeric: bool) -> ColumnTransformer:
    numeric_steps: list[tuple[str, object]] = [
        ("impute", SimpleImputer(strategy="median", add_indicator=True))
    ]
    if scale_numeric:
        numeric_steps.append(("scale", StandardScaler()))
    return ColumnTransformer(
        [
            ("numeric", Pipeline(numeric_steps), NUMERIC),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL,
            ),
            ("binary", "passthrough", BINARY),
        ]
    )


def matrix(frame: pd.DataFrame) -> pd.DataFrame:
    return add_derived(frame)[FEATURES]


def labels(frame: pd.DataFrame) -> np.ndarray:
    return frame[TARGET].astype(int).to_numpy()

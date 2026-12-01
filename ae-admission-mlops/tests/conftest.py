from __future__ import annotations

import pandas as pd
import pytest

from ae_admission_mlops.config import Settings
from ae_admission_mlops.generator import generate_month
from ae_admission_mlops.validation import validate


@pytest.fixture(scope="session")
def month_raw() -> pd.DataFrame:
    return generate_month(pd.Period("2025-06", freq="M"), n=3000, seed=7)


@pytest.fixture(scope="session")
def month_clean(month_raw: pd.DataFrame) -> pd.DataFrame:
    clean, _ = validate(month_raw)
    return clean


@pytest.fixture(scope="session")
def train_and_holdout() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    months = [pd.Period(m, freq="M") for m in ("2025-03", "2025-04", "2025-05", "2025-06")]
    frames = [validate(generate_month(m, n=2500, seed=11))[0] for m in months]
    train = pd.concat(frames[:2], ignore_index=True)
    return train, frames[2], frames[3]


@pytest.fixture
def small_settings(tmp_path, monkeypatch) -> Settings:
    monkeypatch.setenv("AE_MLOPS_ARTIFACTS", str(tmp_path / "artifacts"))
    monkeypatch.setenv("AE_MLOPS_ATTENDANCES_PER_MONTH", "1500")
    monkeypatch.setenv("AE_MLOPS_TRAIN_MONTHS", "3")
    monkeypatch.setenv("AE_MLOPS_BOOTSTRAP", "40")
    return Settings()

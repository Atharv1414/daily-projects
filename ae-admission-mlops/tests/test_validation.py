import numpy as np
import pandas as pd
import pytest

from ae_admission_mlops.exceptions import DataContractError
from ae_admission_mlops.validation import validate


def test_clean_month_passes_and_drops_duplicates(month_raw):
    clean, report = validate(month_raw)
    assert report.ok
    assert clean["attendance_id"].is_unique
    assert report.quarantined == len(month_raw) - len(clean) > 0
    assert any(i.check == "duplicates" for i in report.issues)


def test_impossible_ages_are_quarantined(month_raw):
    broken = month_raw.copy()
    broken.loc[broken.index[:5], "age"] = 150.0
    clean, report = validate(broken)
    assert clean["age"].max() <= 110
    assert any(i.check == "range" and i.column == "age" for i in report.issues)


def test_unknown_category_is_quarantined(month_raw):
    broken = month_raw.copy()
    broken["arrival_mode"] = broken["arrival_mode"].astype(object)
    broken.loc[broken.index[0], "arrival_mode"] = "helicopter"
    clean, report = validate(broken)
    assert "helicopter" not in set(clean["arrival_mode"])
    assert any(i.check == "allowed_values" for i in report.issues)


def test_missing_column_is_fatal(month_raw):
    with pytest.raises(DataContractError, match="missing required columns"):
        validate(month_raw.drop(columns=["triage_category"]))


def test_wrong_type_is_fatal(month_raw):
    broken = month_raw.copy()
    broken["age"] = broken["age"].astype(str)
    with pytest.raises(DataContractError, match="wrong type"):
        validate(broken)


@pytest.mark.parametrize(
    ("null_share", "severity", "ok"),
    [(0.0, None, True), (0.08, "warning", True), (0.30, "error", False)],
)
def test_null_rate_thresholds(month_raw, null_share, severity, ok):
    frame = month_raw.copy()
    frame["news2"] = frame["news2"].fillna(1.0)
    rng = np.random.default_rng(0)
    frame.loc[rng.random(len(frame)) < null_share, "news2"] = np.nan
    _, report = validate(frame)
    issues = [i for i in report.issues if i.check == "null_rate" and i.column == "news2"]
    assert report.ok is ok
    if severity is None:
        assert not issues
    else:
        assert issues[0].severity == severity


def test_null_in_required_field_is_quarantined(month_raw):
    broken = month_raw.copy()
    broken.loc[broken.index[3], "triage_category"] = np.nan
    clean, _ = validate(broken)
    assert clean["triage_category"].notna().all()
    assert isinstance(clean, pd.DataFrame)

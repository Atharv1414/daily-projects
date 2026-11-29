import math

import pytest
from conftest import snap

from saas_retention.cohorts import average_retention_curve, cohort_retention


def test_logo_and_revenue_retention():
    s = snap(
        [
            ("A", "2025-01", 100),
            ("A", "2025-02", 200),
            ("A", "2025-03", 200),
            ("B", "2025-01", 100),
            ("B", "2025-02", 100),
            ("C", "2025-02", 50),
            ("C", "2025-03", 50),
        ]
    )
    logo = cohort_retention(s, "logo")
    assert logo.loc["2025-01", 1] == 1.0 and logo.loc["2025-01", 2] == 0.5
    assert math.isnan(logo.loc["2025-02", 2])  # not observable yet, not churn
    rev = cohort_retention(s, "revenue")
    assert rev.loc["2025-01", 1] == pytest.approx(1.5)


def test_bad_kind_rejected(data):
    with pytest.raises(ValueError):
        cohort_retention(data.snapshots, "seats")


def test_retention_curve_is_bounded(data):
    curve = average_retention_curve(cohort_retention(data.snapshots, "logo"))
    assert curve.iloc[0] == 1.0
    assert ((curve > 0) & (curve <= 1)).all()

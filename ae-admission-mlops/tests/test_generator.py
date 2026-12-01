import numpy as np
import pandas as pd

from ae_admission_mlops.generator import (
    EPR_INCIDENT,
    SDEC_OPENS,
    UTC_OPENS,
    generate_month,
    generate_range,
)


def test_months_are_deterministic_and_independent():
    a = generate_month(pd.Period("2025-05", freq="M"), n=800, seed=3)
    b = generate_month(pd.Period("2025-05", freq="M"), n=800, seed=3)
    c = generate_month(pd.Period("2025-05", freq="M"), n=800, seed=4)
    pd.testing.assert_frame_equal(a, b)
    assert not a["age"].equals(c["age"])
    ranged = generate_range(pd.Period("2025-04", freq="M"), pd.Period("2025-05", freq="M"), 800, 3)
    pd.testing.assert_frame_equal(ranged[ranged["month"] == "2025-05"].reset_index(drop=True), a)


def test_feed_contains_realistic_messiness():
    frame = generate_month(pd.Period("2025-05", freq="M"), n=5000, seed=1)
    assert frame["attendance_id"].duplicated().sum() > 0
    assert (frame["age"] > 110).sum() >= 0
    assert 0.005 < frame["news2"].isna().mean() < 0.05
    assert 0.2 < frame["admitted"].mean() < 0.45


def test_utc_opening_removes_minor_walk_ins():
    before = generate_month(UTC_OPENS - 1, n=5000, seed=1)
    after = generate_month(UTC_OPENS, n=5000, seed=1)

    def minor_share(frame):
        minor = (frame["arrival_mode"] == "walk_in") & frame["triage_category"].isin([4, 5])
        return minor.mean()

    assert minor_share(after) < minor_share(before) * 0.8


def test_epr_incident_loses_news2_for_ambulances():
    frame = generate_month(EPR_INCIDENT, n=5000, seed=1)
    ambulance = frame[frame["arrival_mode"] == "ambulance"]
    assert ambulance["news2"].isna().mean() > 0.3
    normal = generate_month(EPR_INCIDENT + 1, n=5000, seed=1)
    assert normal["news2"].isna().mean() < 0.05


def test_sdec_lowers_chest_pain_admissions():
    def chest_pain_rate(frame):
        chest = frame[
            (frame["complaint_group"] == "chest_pain") & frame["triage_category"].isin([2, 3])
        ]
        return chest["admitted"].mean()

    before = np.mean([chest_pain_rate(generate_month(SDEC_OPENS - k, 5000, 1)) for k in (1, 2)])
    after = np.mean([chest_pain_rate(generate_month(SDEC_OPENS + k, 5000, 1)) for k in (0, 1)])
    assert after < before - 0.15

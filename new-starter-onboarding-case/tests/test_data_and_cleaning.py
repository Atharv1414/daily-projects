import pandas as pd

from new_starter_onboarding_case import cleaning
from new_starter_onboarding_case.config import Settings
from new_starter_onboarding_case.datagen import ALIASES, generate


def test_generation_is_deterministic():
    a, ha = generate(Settings(hires=200))
    b, hb = generate(Settings(hires=200))
    pd.testing.assert_frame_equal(a, b)
    pd.testing.assert_frame_equal(ha, hb)


def test_the_raw_export_is_messy_on_purpose(small):
    raw = small["raw"]
    assert raw["timestamp"].isna().any()
    assert (raw["timestamp"] < pd.Timestamp("2000-01-01")).any()
    assert raw.duplicated(["case_id", "activity", "timestamp"]).any()
    variants = {v for vs in ALIASES.values() for v in vs}
    assert raw["activity"].isin(variants).any()


def test_cleaning_removes_every_problem_and_logs_it(small):
    log, clog = small["log"], small["clog"]
    assert not log["timestamp"].isna().any()
    assert log["timestamp"].min() >= pd.Timestamp("2025-01-01")
    assert not log.duplicated(["case_id", "activity", "timestamp"]).any()
    assert not log["activity"].isin({v for vs in ALIASES.values() for v in vs}).any()
    rules = dict(clog.steps)
    assert rules["Rows kept"] == len(log)
    assert rules["Dropped: exact duplicate rows"] > 0
    assert "| Rule | Rows affected |" in clog.as_markdown()


def test_every_case_starts_with_its_offer(small):
    log = small["log"]
    first = log.sort_values("timestamp").groupby("case_id")["activity"].first()
    assert (first == "Offer accepted").mean() > 0.999


def test_a_case_without_its_offer_is_dropped():
    raw = pd.DataFrame(
        {
            "case_id": ["A", "A", "B"],
            "activity": ["Offer accepted", "Contract sent", "Contract sent"],
            "timestamp": pd.to_datetime(["2025-03-03", "2025-03-04", "2025-03-04"]),
            "resource": ["x", "y", "z"],
        }
    )
    log, clog = cleaning.clean_log(raw)
    assert set(log["case_id"]) == {"A"}
    assert dict(clog.steps)["Dropped: cases whose offer row was lost"] == 1


def test_outcomes_are_only_known_when_they_can_be(small):
    hires = small["hires"]
    assert hires.loc[hires["status"] != "started", "left_within_90"].isna().all()
    started = hires[hires["status"] == "started"]
    recent = pd.to_datetime(started["start_date"]) > pd.Timestamp("2026-09-01")
    assert started.loc[recent, "left_within_90"].isna().all()

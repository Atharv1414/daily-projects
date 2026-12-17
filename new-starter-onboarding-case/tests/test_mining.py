import pandas as pd
import pytest

from new_starter_onboarding_case import mining


def _log(rows):
    return pd.DataFrame(
        [{"case_id": c, "activity": a, "timestamp": pd.Timestamp(t)} for c, a, t in rows]
    )


TINY = _log(
    [
        ("A", "Offer accepted", "2025-03-03 09:00"),
        ("A", "Contract sent", "2025-03-04 09:00"),
        ("A", "Contract signed", "2025-03-06 09:00"),
        ("B", "Offer accepted", "2025-03-03 09:00"),
        ("B", "Contract sent", "2025-03-05 09:00"),
        ("B", "Contract signed", "2025-03-06 09:00"),
        ("C", "Offer accepted", "2025-03-03 09:00"),
        ("C", "Contract signed", "2025-03-04 09:00"),
        ("C", "Contract sent", "2025-03-05 09:00"),
    ]
)


def test_variants_count_paths_and_shares():
    v = mining.variants(TINY)
    assert v["cases"].tolist() == [2, 1]
    assert v["share"].sum() == pytest.approx(1)
    assert v.iloc[0]["variant"] == "Offer accepted → Contract sent → Contract signed"


def test_directly_follows_counts_and_waits():
    dfg = mining.directly_follows(TINY).set_index(["source", "target"])
    step = dfg.loc[("Offer accepted", "Contract sent")]
    assert step["count"] == 2
    assert step["median_days"] == pytest.approx(1.5)
    assert ("Contract signed", "Contract sent") in dfg.index


def test_conformance_flags_signing_before_sending():
    c = mining.conformance(TINY)
    assert c.loc["A", "conforms"] and c.loc["B", "conforms"]
    assert not c.loc["C", "conforms"]


def test_case_table_derives_readiness_and_timing(small):
    cases = small["cases"]
    started = cases[cases["status"] == "started"]
    assert started["days_to_start"].min() >= 14
    assert set(started["day_one_ready"].unique()) <= {0.0, 1.0}
    assert cases.loc[cases["status"] != "started", "day_one_ready"].isna().all()
    late = started[started["days_to_start"] > 14.5]
    assert (late["on_time"] == 0).all()


def test_stage_times_are_positive_and_ranked(small):
    stages = mining.stage_times(small["cases"])
    assert (stages["median_days"] > 0).all()
    assert stages["case_days_total"].is_monotonic_decreasing


def test_critical_path_shares_sum_to_one(small):
    crit = mining.critical_path(small["cases"])
    assert crit.sum() == pytest.approx(1)
    assert crit.index[0] in {"DBS check cleared", "References received"}

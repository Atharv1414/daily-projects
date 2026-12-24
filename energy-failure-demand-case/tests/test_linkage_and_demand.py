import pandas as pd
import pytest

from energy_failure_demand_case import config as c
from energy_failure_demand_case import demand
from energy_failure_demand_case.linkage import link


def contacts(*rows):
    """(customer, day of March, code) each."""
    df = pd.DataFrame(rows, columns=["customer_id", "day", "reason_code"])
    df["contact_id"] = [f"C{i}" for i in range(len(df))]
    df["date"] = pd.Timestamp("2026-03-01") + pd.to_timedelta(df["day"], unit="D")
    df["started_at"] = df["date"] + pd.Timedelta(hours=10)
    df["handle_minutes"] = 10.0
    df["marked_resolved"] = True
    df["team"] = 1
    return df


def attempts(*rows, window=14):
    return link(contacts(*rows), window)["attempt"].tolist()


def test_close_contacts_about_the_same_family_are_one_problem():
    assert attempts(("X", 0, "bill_high"), ("X", 5, "bill_estimated"), ("X", 12, "bill_high")) == [
        1,
        2,
        3,
    ]


def test_a_long_gap_starts_a_new_problem():
    assert attempts(("X", 0, "bill_high"), ("X", 14, "bill_high"), ("X", 29, "bill_high")) == [
        1,
        2,
        1,
    ]


def test_other_customers_and_other_topics_are_separate():
    assert attempts(("X", 0, "bill_high"), ("Y", 1, "bill_high"), ("X", 2, "moving")) == [1, 1, 1]


def test_a_vague_code_takes_the_cause_of_its_problem():
    df = link(contacts(("X", 0, "smart_fault"), ("X", 3, "complaint"), ("X", 6, "smart_fault")), 14)
    assert df["attempt"].tolist() == [1, 2, 3]
    assert set(df["cause"]) == {"smart_fault"}
    late = link(contacts(("X", 0, "general"), ("X", 3, "moving"), ("X", 5, "bill_high")), 14)
    assert late["cause"].tolist() == ["moving", "moving", "bill_high"]


def test_contacts_without_a_customer_are_never_linked():
    assert attempts((None, 0, "bill_high"), (None, 1, "bill_high")) == [1, 1]


def test_linking_doesnt_depend_on_row_order():
    df = contacts(
        ("X", 0, "bill_high"), ("Y", 1, "tariff"), ("X", 4, "general"), ("X", 30, "moving")
    )
    a = link(df, 14).set_index("contact_id")["attempt"]
    b = link(df.sample(frac=1, random_state=3), 14).set_index("contact_id")["attempt"]
    assert a.sort_index().equals(b.sort_index())


def test_linkage_is_good_against_the_planted_truth(results):
    assert results.score.precision > 0.75
    assert results.score.recall > 0.75
    assert results.score.repeats_found == pytest.approx(results.score.repeats_true, rel=0.12)


def test_the_window_comes_from_the_data(results):
    w = results.window
    assert 8 <= w.days <= 30
    assert w.hazard.iloc[1:6].mean() > 4 * w.background


def test_kinds_of_demand():
    df = link(
        contacts(
            ("X", 0, "tariff"), ("X", 3, "tariff"), ("Y", 0, "bill_high"), ("Z", 0, "general")
        ),
        14,
    )
    assert demand.classify(df)["kind"].tolist() == ["value", "repeat", "failure", "unknown"]


def test_shares_add_up(results):
    assert sum(results.summary.shares.values()) == pytest.approx(1)
    assert sum(results.summary.minutes_share.values()) == pytest.approx(1)
    assert results.causes["contacts"].sum() + (results.contacts["cause"] == "unknown").sum() == len(
        results.contacts
    )


def test_advisers_overstate_what_they_settle(results):
    assert results.summary.marked_resolved > results.summary.settled_first_time + 0.08


def test_pilot_recovers_the_planted_effects(results):
    p = results.pilot
    # False links add the same noise to both groups, so the measured effect is a little weaker.
    assert p.low < c.PILOT_REPEAT_EFFECT + 0.06 < p.high + 0.06
    assert p.time_low < c.PILOT_TIME_EFFECT < p.time_high
    assert p.p_value < 0.01


def test_pilot_ignores_contacts_without_time_to_come_back(results):
    counted = results.pilot.pilot_contacts + results.pilot.control_contacts
    first = results.contacts[
        (results.contacts["attempt"] == 1) & results.contacts["customer_id"].notna()
    ]
    assert counted < (first["date"] >= pd.Timestamp(c.PILOT_START)).sum()

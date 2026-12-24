import pandas as pd
import pytest

from energy_failure_demand_case import config as c
from energy_failure_demand_case import datagen
from energy_failure_demand_case.cleaning import clean, tidy_code


def raw_rows(**changes):
    base = {
        "contact_id": ["A", "B", "C"],
        "customer_id": ["FW1", "FW1", None],
        "started_at": pd.to_datetime(["2026-03-02 10:00", "2026-03-04 11:00", "2026-03-04 09:00"]),
        "channel": ["phone", "Phone ", "email"],
        "team": [1, 2, 3],
        "reason_code": ["bill_high", "BILL HIGH", "general"],
        "handle_minutes": [8.0, 10.0, 6.0],
        "marked_resolved": [True, True, False],
    }
    return pd.DataFrame({**base, **changes})


def test_generator_is_repeatable():
    a = datagen.export(datagen.generate(3000, 5), 5)
    pd.testing.assert_frame_equal(a, datagen.export(datagen.generate(3000, 5), 5))
    assert not a.equals(datagen.export(datagen.generate(3000, 6), 6))


def test_contacts_fall_in_opening_hours():
    at = datagen.generate(20_000, 1)["stamp"]
    when = pd.to_datetime(at, unit="s")
    assert when.dt.hour.between(c.OPEN_HOUR, c.CLOSE_HOUR - 1).all()
    assert when.dt.day_of_week.max() == 4
    assert not when.dt.date.isin(c.BANK_HOLIDAYS).any()


def test_a_problem_always_comes_back_later():
    truth = datagen.generate(20_000, 1).sort_values(["problem", "attempt"])
    gaps = truth.groupby("problem")["stamp"].diff().dropna()
    assert (gaps > 0).all()


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("BILL HIGH", "bill_high"),
        ("Bill-High", "bill_high"),
        ("bill_high ", "bill_high"),
        ("COT", "moving"),
        ("SMETS fault", "smart_fault"),
        ("complaint", "complaint"),
        ("???", "general"),
    ],
)
def test_reason_codes_are_standardised(code, expected):
    assert tidy_code(code) == expected


def test_every_planted_spelling_is_understood():
    for good, spellings in datagen._VARIANTS.items():
        assert {tidy_code(s) for s in spellings} == {good}


def test_cleaning_fixes_each_fault_and_logs_it():
    raw = raw_rows(handle_minutes=[8.0, -700.0, -6.0])
    raw = pd.concat([raw, raw.iloc[[0]]])
    df, log = clean(raw)
    assert len(df) == 3
    assert log.touched("Exported twice") == 1
    assert log.touched("Handling time below zero") == 2
    assert log.touched("Handling time over three hours") == 1  # hidden behind a minus sign
    assert log.touched("No customer number") == 1
    by_id = df.set_index("contact_id")
    assert by_id.loc["B", "handle_minutes"] == 8.0  # the median for the reason
    assert by_id.loc["C", "handle_minutes"] == 6.0
    assert set(df["channel"]) == {"phone", "email"}


def test_the_truth_never_reaches_the_analysis(results):
    assert "problem" not in results.contacts

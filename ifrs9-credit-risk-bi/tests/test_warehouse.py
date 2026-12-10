import dataclasses

import pandas as pd
import pytest

from ifrs9_credit_risk_bi.generator import MODEL_V2_MONTH, generate, month_ends
from ifrs9_credit_risk_bi.validation import DRIVERS, run_checks
from ifrs9_credit_risk_bi.warehouse import BuildError, build

from .conftest import one


def test_every_control_passes(checks):
    assert len(checks) == 12
    assert [c.name for c in checks if not c.passed] == []


def test_the_extracts_really_are_untidy(extracts, con):
    ledger = extracts.ledger
    assert ledger.duplicated(["account_id", "month_end"]).sum() > 100
    assert ledger["days_past_due"].isna().sum() > 100
    assert extracts.accounts["brand"].nunique() > 3
    assert one(con, "select count(distinct brand) from dim_account") == 3
    assert one(con, "select count(*) from quarantine_ledger") == 40


def test_the_latest_load_wins(extracts, con):
    kept = con.execute(
        "select account_id, month_end::timestamp as month_end, balance::double as kept"
        " from stg_ledger"
    ).df()
    fixes = extracts.ledger[extracts.ledger["load_seq"] == 2]
    both = fixes.merge(kept, on=["account_id", "month_end"])
    assert len(both) == len(fixes) > 0
    assert (both["balance"] - both["kept"]).abs().max() < 0.001


def test_same_seed_same_bank():
    a, b = (generate(seed=5, opening=400, monthly=10) for _ in range(2))
    for name, frame in a.tables().items():
        pd.testing.assert_frame_equal(frame, b.tables()[name])
    assert not a.ledger.equals(generate(seed=6, opening=400, monthly=10).ledger)


def test_probation_holds_an_account_in_stage_3(con):
    """Three clean month ends are needed after the last one at 90 days."""
    history = con.execute(
        """
        select account_id, month_end, days_past_due >= 90 as bad, stage = 3 as three
        from fct_account_month order by account_id, month_end
        """
    ).df()
    recent = history.groupby("account_id")["bad"].transform(
        lambda s: s.astype(int).rolling(4, min_periods=1).max()
    )
    assert (history["three"] == (recent == 1)).all()
    assert (history["three"] & ~history["bad"]).sum() > 0


def test_transfers_caused_by_a_new_model_belong_to_the_model(con):
    """Higher PDs push some accounts over the one-point threshold though nobody got worse."""
    month = month_ends()[MODEL_V2_MONTH].date()
    moved = con.execute(
        """
        select * from fct_ecl_movement
        where opening_stage = 1 and closing_stage = 2 and stage_on_old_model = 1
        """
    ).df()
    assert set(pd.to_datetime(moved["month_end"]).dt.date) == {month}
    assert (
        0
        < len(moved)
        < 0.03 * one(con, "select count(*) from fct_account_month where month_end = ?", month)
    )
    assert (moved["stage_transfer"].abs() < 1e-9).all()
    assert (moved["model_change"] > 0).all()


def test_model_change_appears_once(con):
    rows = con.execute(
        "select month_end, sum(abs(model_change)) as m from mart_movement group by 1 order by 1"
    ).fetchall()
    changed = [month for month, amount in rows if amount > 1e-6]
    assert changed == [month_ends()[MODEL_V2_MONTH].date()]


def test_scenarios_only_move_the_allowance_when_they_are_reset(con):
    starts = {r[0] for r in con.execute("select valid_from from dim_scenario_set").fetchall()}
    rows = con.execute(
        "select month_end, sum(abs(economic_scenarios)) from mart_movement group by 1"
    ).fetchall()
    assert {month for month, amount in rows if amount > 1e-6} <= starts


def test_drivers_add_up_over_any_period(con):
    total = " + ".join(f"sum({d})" for d in DRIVERS)
    opening, change, closing = con.execute(
        f"""
        select
            sum(opening_ecl) filter (where month_end = (select min(month_end) from mart_movement)),
            {total},
            sum(closing_ecl) filter (where month_end = (select max(month_end) from mart_movement))
        from mart_movement
        """
    ).fetchone()
    assert opening + change == pytest.approx(closing, abs=0.01)


def test_migration_covers_the_whole_opening_book(con):
    gap = one(
        con,
        """
        select max(abs(m.accounts - p.accounts)) from (
            select month_end, sum(accounts) as accounts
            from mart_migration where from_state <> 'New' group by 1
        ) as m
        inner join dim_month as d using (month_end)
        inner join (select month_end, sum(accounts) as accounts from mart_position group by 1) as p
            on d.previous_month_end = p.month_end
        """,
    )
    assert gap == 0


def test_vintage_curves_never_fall(con):
    falls = one(
        con,
        """
        select count(*) from (
            select defaulted_accounts - lag(defaulted_accounts) over (
                partition by brand, product, cohort order by months_on_book) as step
            from mart_vintage
        ) where step < 0
        """,
    )
    assert falls == 0
    assert one(con, "select count(*) from mart_vintage where cohort < '2024 Q1'") == 0


def test_calibration_counts_match_a_direct_count(con):
    observed = one(con, "select min(observed_at) from mart_calibration")
    frame = con.execute("select account_id, month_end, stage, days_past_due from fct_account_month")
    frame = frame.df()
    frame["month_end"] = pd.to_datetime(frame["month_end"])
    start = pd.Timestamp(observed)
    good = frame[(frame["month_end"] == start) & (frame["stage"] < 3)]["account_id"]
    after = frame[
        (frame["month_end"] > start) & (frame["month_end"] <= start + pd.DateOffset(years=1))
    ]
    bad = after[after["days_past_due"] >= 90]["account_id"].unique()
    sql = "select sum(actual_defaults) from mart_calibration where observed_at = ?"
    assert one(con, sql, observed) == good.isin(bad).sum()


# ---- controls must be able to fail ------------------------------------------------------------


def failed(extracts):
    return {c.name for c in run_checks(build(extracts), extracts) if not c.passed}


@pytest.fixture(scope="module")
def small():
    return generate(seed=4, opening=600, monthly=12)


def test_an_unexplained_ledger_difference_is_caught(small):
    ledger = small.general_ledger.copy()
    ledger.loc[5, "gl_balance"] += 0.02
    broken = dataclasses.replace(small, general_ledger=ledger)
    assert failed(broken) == {"Loans agree with the general ledger"}


def test_bad_scenario_weights_are_caught(small):
    scenarios = small.scenarios.copy()
    scenarios.loc[0, "weight"] += 0.1
    broken = dataclasses.replace(small, scenarios=scenarios)
    assert "Scenario weights add up to one" in failed(broken)


def test_a_missing_event_is_caught(small):
    broken = dataclasses.replace(small, events=small.events.iloc[1:])
    assert failed(broken) == {"Accounts that leave have a reason"}


def test_a_grade_without_a_parameter_is_caught(small):
    gap = small.model_parameters
    gap = gap[~((gap["product"] == "MTG") & (gap["grade"] == 3))]
    with pytest.raises(KeyError):
        # The independent calculation refuses to guess.
        failed(dataclasses.replace(small, model_parameters=gap))


def test_build_errors_name_the_file(small):
    broken = dataclasses.replace(small, events=small.events.drop(columns="amount"))
    with pytest.raises(BuildError, match="01_staging.sql"):
        build(broken)

import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st

from workforce_pay_gap_bi import gpg


def test_gap_formula_and_sign():
    assert gpg.gap(20.0, 18.0) == 10.0
    assert gpg.gap(20.0, 22.0) == -10.0  # women paid more: a negative gap
    with pytest.raises(ValueError):
        gpg.gap(0.0, 10.0)


@given(st.integers(min_value=0, max_value=10_000))
def test_quartiles_are_as_equal_as_possible(n):
    sizes = gpg.quartile_sizes(n)
    assert sum(sizes) == n and max(sizes) - min(sizes) <= 1
    assert sizes == sorted(sizes, reverse=True)


def test_ties_alternate_genders():
    frame = pd.DataFrame(
        {
            "employee_id": [1, 2, 3, 4, 5, 6],
            "gender": ["F", "F", "F", "M", "M", "M"],
            "hourly_rate": [15.0, 15.0, 15.0, 15.0, 15.0, 15.0],
        }
    )
    assert gpg.interleave_ties(frame).gender.tolist() == ["F", "M", "F", "M", "F", "M"]


def test_hand_worked_example_through_sql(tiny_con):
    s = tiny_con.execute("SELECT * FROM mart_gpg_summary WHERE report_year = 2026").df().iloc[0]
    men = (18.6667 + 37.3333) / 2
    women = 18.6667
    assert s.full_pay_relevant == 4  # employee 5 is on reduced pay
    assert s.relevant_employees == 5
    assert s.mean_gap_pct == pytest.approx(round(100 * (men - women) / men, 1))
    assert s.median_gap_pct == pytest.approx(round(100 * (men - women) / men, 1))
    # Bonus: men 1000 and 3000 (mean 2000), the one woman paid 1000 -> 50% gap.
    assert s.bonus_mean_gap_pct == 50.0
    assert s.pct_male_bonus == 100.0
    assert s.pct_female_bonus == pytest.approx(33.3)
    q = tiny_con.execute(
        "SELECT quartile, pct_female FROM mart_gpg_quartiles WHERE report_year = 2026 "
        "ORDER BY quartile"
    ).fetchall()
    # Four people at 18.67, 18.67, 18.67, 37.33: the three equal rates alternate F, M, F.
    assert q == [(1, 100.0), (2, 0.0), (3, 100.0), (4, 0.0)]


def test_reference_agrees_on_the_hand_worked_example(tiny):
    ref = gpg.compute(tiny, 2026)
    assert ref.full_pay_relevant == 4
    assert ref.bonus_mean_gap_pct == 50.0
    assert ref.quartile_pct_female == (100.0, 0.0, 100.0, 0.0)


@pytest.mark.parametrize("year", [2022, 2024, 2026])
def test_sql_and_pandas_agree_on_generated_data(con, data, year):
    sql = con.execute(f"SELECT * FROM mart_gpg_summary WHERE report_year = {year}").df().iloc[0]
    ref = gpg.compute(data, year)
    assert ref.full_pay_relevant == sql.full_pay_relevant
    assert ref.mean_gap_pct == pytest.approx(sql.mean_gap_pct, abs=0.11)
    assert ref.median_gap_pct == pytest.approx(sql.median_gap_pct, abs=0.11)

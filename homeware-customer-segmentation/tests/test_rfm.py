import numpy as np
import pandas as pd
import pytest
from conftest import make_lines

from homeware_segmentation.cleaning import clean_orders
from homeware_segmentation.rfm import (
    SEGMENT_ORDER,
    holdout_evaluation,
    lorenz_curve,
    quintile_score,
    revenue_concentration,
    rfm_table,
    score_rfm,
    segment_for,
    segment_summary,
)

AS_OF = pd.Timestamp("2026-04-01")


@pytest.fixture
def small():
    raw = make_lines(
        [
            ("1", "2026-01-01", "C1", "A", 1, 100.0),
            ("2", "2026-03-20", "C1", "A", 1, 50.0),
            ("3", "2026-02-01", "C2", "A", 2, 10.0),
            ("R3", "2026-02-10", "C2", "A", -1, 10.0),
            ("4", "2026-04-05", "C2", "A", 1, 10.0),  # after as_of: ignored
        ]
    )
    sales, returns, _ = clean_orders(raw)
    return sales, returns


def test_rfm_table_hand_calculated(small):
    table = rfm_table(*small, AS_OF)
    assert table.loc["C1"].tolist() == [12, 2, 150.0]
    assert table.loc["C2"].tolist() == [59, 1, 10.0]


def test_quintile_score_orders_and_range():
    values = pd.Series(np.arange(1, 101))
    scores = quintile_score(values)
    assert scores.iloc[0] == 1 and scores.iloc[-1] == 5
    assert scores.value_counts().tolist() == [20] * 5
    assert quintile_score(values, higher_is_better=False).iloc[0] == 5


def test_every_rf_cell_has_a_segment():
    names = {segment_for(r, f) for r in range(1, 6) for f in range(1, 6)}
    assert names == set(SEGMENT_ORDER)
    assert segment_for(5, 5) == "Champions"
    assert segment_for(1, 1) == "Hibernating"
    assert segment_for(5, 1) == "New Customers"
    with pytest.raises(ValueError):
        segment_for(0, 9)


def test_segment_summary_shares_sum_to_one(cleaned):
    sales, returns = cleaned
    scored = score_rfm(rfm_table(sales, returns, AS_OF + pd.Timedelta(days=300)))
    summary = segment_summary(scored)
    assert summary["customer_share"].sum() == pytest.approx(1)
    assert summary["revenue_share"].sum() == pytest.approx(1)
    assert summary["customers"].sum() == len(scored)
    assert summary.loc["Champions", "avg_monetary"] > summary.loc["Hibernating", "avg_monetary"]


@pytest.mark.parametrize(
    "values,expected",
    [([5, 5, 5, 5], 0.0), ([0, 0, 0, 10], 0.75)],
)
def test_gini(values, expected):
    assert revenue_concentration(pd.Series(values, dtype=float))["gini"] == pytest.approx(expected)


def test_top_share_and_empty():
    conc = revenue_concentration(pd.Series([50.0] + [5.0] * 9 + [0.0] * 0))
    assert conc["top_10_share"] == pytest.approx(50 / 95)
    assert revenue_concentration(pd.Series([], dtype=float))["gini"] == 0.0


def test_lorenz_endpoints():
    x, y = lorenz_curve(pd.Series([3.0, 1.0, 6.0]))
    assert (x[0], y[0], x[-1], y[-1]) == (0.0, 0.0, 1.0, 1.0)
    assert y[1] == pytest.approx(0.6)


def test_holdout_segments_rank_future_behaviour(cleaned):
    sales, returns = cleaned
    cutoff = pd.Timestamp("2026-09-01")
    result = holdout_evaluation(sales, returns, cutoff, horizon_days=90)
    assert result.attrs["horizon_days"] == 90
    assert 0 < result.attrs["base_rate"] < 1
    assert result.loc["Champions", "repurchase_rate"] > result.loc["Hibernating", "repurchase_rate"]
    assert result.loc["Champions", "lift"] > 1


def test_rfm_table_empty_before_first_order(small):
    assert rfm_table(*small, pd.Timestamp("2020-01-01")).empty

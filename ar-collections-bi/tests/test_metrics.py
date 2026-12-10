"""Semantic-layer tests: RAG rules, formatting and value-weighted roll-ups."""

from __future__ import annotations

import pytest

from ar_collections_bi.metrics import (
    KPI_BY_KEY,
    KPIS,
    Kpi,
    kpi_catalogue_markdown,
    kpi_summary,
    members,
    monthly,
)


@pytest.mark.parametrize(
    ("value", "expected"), [(55.0, "green"), (58.0, "green"), (60.0, "amber"), (62.0, "amber"), (70.0, "red")]
)
def test_rag_lower_is_better(value, expected):
    assert KPI_BY_KEY["dso_days"].rag(value) == expected


@pytest.mark.parametrize(("value", "expected"), [(80.0, "green"), (70.0, "amber"), (50.0, "red")])
def test_rag_higher_is_better(value, expected):
    assert KPI_BY_KEY["cei_pct"].rag(value) == expected


def test_rag_without_target_or_value():
    assert KPI_BY_KEY["closing_ar"].rag(1e6) == "none"
    assert KPI_BY_KEY["dso_days"].rag(None) == "none"
    assert Kpi("x", "X", "pct", "d", "f", target=5.0).rag(6.0) == "red"


def test_format_units():
    assert KPI_BY_KEY["closing_ar"].format(10_259_926.79) == "£10.26m"
    assert KPI_BY_KEY["closing_ar"].format(568_000) == "£568k"
    assert KPI_BY_KEY["cei_pct"].format(64.24) == "64.2%"
    assert KPI_BY_KEY["dso_days"].format(61.53) == "61.5 days"
    assert KPI_BY_KEY["dso_days"].format(float("nan")) == "n/a"


def test_summary_has_every_kpi_with_change(con):
    summary = kpi_summary(con)
    assert summary["key"].tolist() == [k.key for k in KPIS]
    assert (summary["month"] == "Nov 2026").all()
    row = summary.set_index("key").loc["dso_days"]
    assert row["change"] == pytest.approx(row["value"] - row["previous"])


def test_ratios_are_weighted_not_averaged(con):
    regions = monthly(con, "Region", "North").iloc[-1]
    whole = monthly(con).iloc[-1]
    by_region = con.execute(
        "SELECT SUM(overdue_ar) / SUM(closing_ar) * 100 FROM v_ar_kpi_monthly "
        "WHERE dimension = 'Region' AND month_end = (SELECT MAX(month_end) FROM v_ar_kpi_monthly)"
    ).fetchall()[0][0]
    assert whole["overdue_pct"] == pytest.approx(by_region, abs=0.05)
    assert regions["closing_ar"] < whole["closing_ar"]


def test_members_and_bad_slices(con):
    assert members(con, "Segment") == ["Contractor", "Housebuilder", "Public Sector", "Retailer"]
    assert len(members(con, "Collector")) == 6
    with pytest.raises(ValueError, match="dimension"):
        monthly(con, "Product", "X")
    with pytest.raises(ValueError, match="no data"):
        monthly(con, "Region", "Wales")


def test_catalogue_lists_every_kpi():
    text = kpi_catalogue_markdown()
    for k in KPIS:
        assert k.name in text and k.formula in text

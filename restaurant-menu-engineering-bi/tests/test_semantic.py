import pytest

from restaurant_menu_engineering_bi.semantic import SemanticError, build_query, format_value, query


def test_metric_totals_match_fact(con):
    total = con.execute("SELECT sum(net_sales) FROM fact_sales_line").fetchone()[0]
    by_site = query(con, ["net_sales"], by=["site"])
    assert len(by_site) == 5
    assert by_site["net_sales"].sum() == pytest.approx(float(total))


def test_ratio_metric_is_ratio_of_sums(con):
    row = query(con, ["gp_pct", "net_sales", "food_cost"]).iloc[0]
    assert row["gp_pct"] == pytest.approx(1 - row["food_cost"] / row["net_sales"])


def test_filters_are_parameterised(con):
    sql, params = build_query(["units"], ["category"], {"site": "Saltmarsh Margate"})
    assert "?" in sql and params == ["Saltmarsh Margate"]
    df = query(con, ["units"], ["category"], {"site": "Saltmarsh Margate"})
    assert set(df["category"]) == {"Starters", "Mains", "Sides", "Desserts", "Drinks"}


def test_injection_in_filter_value_returns_nothing(con):
    df = query(con, ["units"], where={"site": "x' OR '1'='1"})
    assert df["units"].isna().all()


@pytest.mark.parametrize(
    ("metrics", "by"), [(["profit; DROP TABLE x"], []), (["units"], ["colour"]), ([], [])]
)
def test_unknown_names_rejected(metrics, by):
    with pytest.raises(SemanticError):
        build_query(metrics, by)


def test_format_value():
    assert format_value("net_sales", 1234.4) == "£1,234"
    assert format_value("gp_pct", 0.6667) == "66.7%"
    assert format_value("units", 1500) == "1,500"
    assert format_value("units", float("nan")) == "-"

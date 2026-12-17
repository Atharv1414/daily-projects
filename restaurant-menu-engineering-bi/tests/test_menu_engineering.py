import pytest

from restaurant_menu_engineering_bi.menu_engineering import (
    CLASSES,
    classify,
    latest_complete_quarter,
    matrix,
    recommendations,
)


@pytest.mark.parametrize(
    ("mix", "cm", "expected"),
    [(0.20, 10.0, "Star"), (0.20, 5.0, "Plowhorse"), (0.02, 10.0, "Puzzle"), (0.02, 5.0, "Dog")],
)
def test_classify_quadrants(mix, cm, expected):
    # 10 items -> popularity threshold 7%; average CM 8.0
    assert classify(mix, cm, n_items=10, avg_cm=8.0) == expected


def test_classify_threshold_is_inclusive():
    assert classify(0.07, 8.0, n_items=10, avg_cm=8.0) == "Star"


def test_classify_rejects_empty_category():
    with pytest.raises(ValueError):
        classify(0.1, 1.0, n_items=0, avg_cm=1.0)


def test_latest_complete_quarter(con):
    assert latest_complete_quarter(con) == "2026-Q2"


def test_menu_mix_sums_to_one_per_category(con):
    df = con.execute(
        "SELECT site_name, category, sum(menu_mix_pct) AS s FROM v_menu_engineering "
        "WHERE year_quarter = '2026-Q2' GROUP BY ALL"
    ).df()
    assert df["s"].between(0.995, 1.005).all()
    assert len(df["site_name"].unique()) == 6  # five sites + "All sites" from GROUPING SETS


def test_sql_classes_match_python_reference(con):
    df = matrix(con, "2026-Q2", "All sites")
    for r in df.itertuples():
        expected = classify(r.menu_mix_pct, r.cm_per_unit, r.items_in_category, r.avg_cm_threshold)
        assert r.menu_class == expected, r.item_name


def test_average_cm_threshold_is_unit_weighted(con):
    df = matrix(con, "2026-Q2", "All sites", "Mains")
    weighted = df["total_cm"].sum() / df["units"].sum()
    assert df["avg_cm_threshold"].iloc[0] == pytest.approx(weighted, abs=0.01)
    assert df["popularity_threshold"].iloc[0] == pytest.approx(0.7 / len(df), abs=1e-4)


def test_recommendations_name_classes(con):
    lines = recommendations(matrix(con, "2026-Q2", "All sites", "Mains"))
    assert lines and all(any(line.startswith(c) for c in CLASSES) for line in lines)


def test_price_review_view(con):
    df = con.execute("SELECT * FROM v_price_review_impact").df()
    assert set(df["item_code"]) >= {"MN01", "MN05"}
    hake = df.set_index("item_code").loc["MN05"]
    assert hake["price_change_pct"] < 0 < hake["units_change_vs_category"]

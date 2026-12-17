import pandas as pd
import pytest

from restaurant_menu_engineering_bi import warehouse
from restaurant_menu_engineering_bi.data_generator import PRICE_REVIEW_DATE, UNKNOWN_ITEM_CODE


def test_all_error_level_quality_checks_pass(con):
    rows = con.execute("SELECT check_name, failing_rows FROM dq_results WHERE severity = 'error'").fetchall()
    assert rows and all(n == 0 for _, n in rows)


def test_duplicates_removed_and_voids_excluded(con, raw_lines):
    assert con.execute("SELECT count(*) FROM stg_check_lines").fetchone()[0] == raw_lines["line_id"].nunique()
    voids = con.execute(
        "SELECT count(*) FROM fact_sales_line f JOIN raw_check_lines r USING (line_id) "
        "WHERE r.line_status = 'VOID'"
    ).fetchone()[0]
    assert voids == 0


def test_unknown_items_are_quarantined_with_a_reason(con):
    df = con.execute("SELECT item_code, reason FROM quarantine_check_lines").df()
    assert not df.empty
    assert (df["item_code"] == UNKNOWN_ITEM_CODE).all()
    assert (df["reason"] == "item_code not on menu price list").all()


def test_net_sales_reconcile_to_raw_lines(con, raw_lines):
    valid = raw_lines.drop_duplicates("line_id")
    valid = valid[(valid.line_status == "OK") & (valid.item_code != UNKNOWN_ITEM_CODE)]
    expected = (valid.qty * valid.unit_price_inc_vat).sum() / 1.2
    actual = con.execute("SELECT sum(net_sales) FROM fact_sales_line").fetchone()[0]
    # lines are stored to 4 decimal places, so allow at most the rounding error of each line
    assert float(actual) == pytest.approx(expected, abs=0.00005 * len(valid))


def test_scd2_point_in_time_cost(con):
    df = con.execute(
        """
        SELECT d.calendar_date, f.food_cost / f.qty AS unit_cost
        FROM fact_sales_line f JOIN dim_date d USING (date_key) JOIN dim_menu_item m USING (item_sk)
        WHERE m.item_code = 'MN01'
        """
    ).df()
    before = df[pd.to_datetime(df.calendar_date).dt.date < PRICE_REVIEW_DATE]
    after = df[pd.to_datetime(df.calendar_date).dt.date >= PRICE_REVIEW_DATE]
    assert before["unit_cost"].round(2).unique().tolist() == [4.60]
    assert after["unit_cost"].round(2).unique().tolist() == [5.10]


def test_menu_item_dimension_versions(con):
    df = con.execute("SELECT * FROM dim_menu_item WHERE item_code = 'MN02' ORDER BY version").df()
    assert df["version"].tolist() == [1, 2]
    assert df["is_current"].tolist() == [False, True]
    assert df.loc[0, "valid_to"].date() == pd.Timestamp(PRICE_REVIEW_DATE).date() - pd.Timedelta(days=1)


def test_delivery_commission_is_thirty_percent(con):
    df = con.execute("SELECT * FROM v_channel_margin").df().set_index("channel")
    assert df.loc["DELIVERY", "commission_pct"] == pytest.approx(0.30, abs=1e-4)
    assert df.loc["DINE_IN", "commission_pct"] == 0
    assert df.loc["DINE_IN", "cm_pct"] > df.loc["DELIVERY", "cm_pct"]
    assert df["sales_share"].sum() == pytest.approx(1.0, abs=1e-3)


def test_covers_not_double_counted(con):
    from_checks = con.execute("SELECT sum(covers) FROM raw_checks WHERE channel = 'DINE_IN'").fetchone()[0]
    from_view = con.execute("SELECT sum(dine_in_covers) FROM v_site_month_kpis").fetchone()[0]
    assert from_view == from_checks


def test_maidstone_has_the_worst_labour_percentage(con):
    df = con.execute(
        "SELECT site_code, sum(labour_cost) / sum(net_sales) AS lab FROM v_site_month_kpis GROUP BY 1"
    ).df()
    assert df.sort_values("lab").iloc[-1]["site_code"] == "MAI"


def test_build_raises_on_failed_quality_check(raw_dir, monkeypatch):
    original = warehouse.render_sql

    def broken(name, raw):
        sql = original(name, raw)
        if name == "03_facts.sql":  # drop one line from the fact to break reconciliation
            sql = sql.replace(
                "FROM stg_valid_lines AS l", "FROM (SELECT * FROM stg_valid_lines LIMIT 10) AS l", 1
            )
        return sql

    monkeypatch.setattr(warehouse, "render_sql", broken)
    with pytest.raises(warehouse.DataQualityError, match="every valid line"):
        warehouse.build(warehouse.connect(), raw_dir)

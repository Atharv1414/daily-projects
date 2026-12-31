from dealer_group_performance_bi.warehouse import row_counts


def test_every_table_loaded(con, data):
    counts = row_counts(con)
    assert counts["fact_vehicle_stock"] == len(data.vehicles)
    assert counts["fact_workshop_job"] == len(data.workshop_jobs)
    assert counts["dim_site"] == 5
    assert counts["fact_tech_attendance"] == 30 * 12


def test_every_job_has_a_known_technician_at_the_same_site(con):
    orphans = con.execute(
        """SELECT count(*) FROM fact_workshop_job j LEFT JOIN dim_technician t USING (technician_id)
           WHERE t.technician_id IS NULL OR t.site_id <> j.site_id"""
    ).fetchone()[0]
    assert orphans == 0


def test_gross_layers_add_up(con):
    diff = con.execute(
        "SELECT max(abs(front_end_gross + back_end_gross - total_gross)) FROM v_vehicle_sale"
    ).fetchone()[0]
    assert diff == 0


def test_sales_view_only_holds_the_reporting_year(con):
    years = con.execute("SELECT DISTINCT year(sold_date) FROM v_vehicle_sale").fetchall()
    assert years == [(2026,)]


def test_weekly_snapshot_matches_a_python_recount(con, data):
    week_end = "2026-06-28"
    v = data.vehicles
    used = v[v.stock_type == "used"]
    import pandas as pd

    we = pd.Timestamp(week_end).date()
    expected = ((used.stock_in_date <= we) & (used.sold_date.isna() | (used.sold_date > we))).sum()
    got = con.execute("SELECT count(*) FROM v_used_stock_weekly WHERE week_end = ?", [week_end]).fetchone()[0]
    assert got == expected


def test_snapshot_week_ends_are_sundays(con):
    days = con.execute("SELECT DISTINCT isodow(week_end) FROM v_used_stock_weekly").fetchall()
    assert days == [(7,)]

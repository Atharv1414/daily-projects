from workforce_pay_gap_bi.generator import generate


def test_generation_is_deterministic_and_messy():
    a, b = generate(seed=3, scale=0.2), generate(seed=3, scale=0.2)
    assert a.events.equals(b.events) and a.payroll.equals(b.payroll)
    ev = a.events
    key = ["employee_id", "event_type", "effective_date"]
    assert ev.duplicated(key).sum() > 0, "the extract should contain re-sends and corrections"
    assert a.employees.gender.isna().any(), "some staff have no recorded gender"


def test_staging_removes_resends_and_keeps_the_latest_correction(tiny_con):
    assert tiny_con.execute("SELECT count(*) FROM stg_events").fetchone()[0] == 9
    salary = tiny_con.execute(
        "SELECT annual_salary FROM stg_events WHERE employee_id = 3 AND event_type = 'PAY_CHANGE'"
    ).fetchone()[0]
    assert salary == 36000  # the later-recorded correction, not the extra zero
    assert tiny_con.execute("SELECT removed_events FROM stg_quality").fetchone()[0] == 2


def test_same_day_transfer_and_termination_ends_as_left(tiny_con):
    rows = tiny_con.execute(
        "SELECT valid_from, valid_to, status, is_current FROM dim_employee "
        "WHERE employee_id = 4 ORDER BY valid_from"
    ).fetchall()
    assert [r[2] for r in rows] == ["active", "left"]
    assert rows[-1][3] is True
    moves = tiny_con.execute(
        "SELECT movement FROM fact_movements WHERE employee_id = 4 ORDER BY movement"
    ).fetchall()
    assert [m[0] for m in moves] == ["HIRE", "TERMINATION", "TRANSFER"]  # both counted


def test_scd2_carries_state_forward_through_leave(tiny_con):
    rows = tiny_con.execute(
        "SELECT status, grade, annual_salary, unit_id FROM dim_employee "
        "WHERE employee_id = 5 ORDER BY valid_from"
    ).fetchall()
    assert rows == [("active", "G3", 36000, "U002"), ("on leave", "G3", 36000, "U002")]


def test_org_hierarchy_paths(tiny_con):
    rows = dict(tiny_con.execute("SELECT unit_id, org_path FROM dim_org").fetchall())
    assert rows == {"U000": "/U000/", "U001": "/U000/U001/", "U002": "/U000/U001/U002/"}
    division = tiny_con.execute("SELECT division FROM dim_org WHERE unit_id = 'U002'").fetchone()
    assert division == ("Division A",)


def test_headcount_snapshot_includes_leave_and_excludes_leavers(tiny_con):
    rows = dict(
        tiny_con.execute(
            "SELECT month_start::VARCHAR, count(*) FROM fact_headcount_monthly "
            "WHERE month_start IN ('2026-05-01', '2026-07-01') GROUP BY 1"
        ).fetchall()
    )
    assert rows == {"2026-05-01": 5, "2026-07-01": 4}


def test_hourly_rate_excludes_overtime_and_uses_days_employed(tiny_con):
    rate = tiny_con.execute(
        "SELECT hourly_rate FROM fact_pay WHERE employee_id = 2 AND pay_period = '2026-04-01'"
    ).fetchone()[0]
    assert abs(rate - 6000 * 7 / 30 / 37.5) < 1e-9


def test_recruitment_accumulating_snapshot(tiny_con):
    row = tiny_con.execute("SELECT furthest_stage, days_to_accept FROM fact_recruitment").fetchone()
    assert row == ("Started", 17)


def test_full_build_row_counts_are_realistic(con):
    counts = dict(con.execute("SELECT table_name, estimated_size FROM duckdb_tables()").fetchall())
    assert counts["fact_pay"] > 40_000
    assert counts["fact_recruitment"] > 15_000

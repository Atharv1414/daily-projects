import json
import shutil

from bus_ticket_elt.cli import main
from bus_ticket_elt.data_generator import generate
from bus_ticket_elt.pipeline import connect, run


def test_every_input_row_is_accounted_for(loaded, con):
    summary, _ = loaded
    rows_in, loaded_rows, rejected = con.execute(
        "SELECT SUM(rows_in), SUM(rows_loaded), SUM(rows_rejected) "
        "FROM etl_file_manifest WHERE status='loaded'"
    ).fetchall()[0]
    assert rows_in == loaded_rows + rejected
    assert con.execute("SELECT COUNT(*) FROM fact_ticket_sale").fetchall()[0][0] == summary.rows_loaded


def test_duplicate_resend_is_not_loaded_twice(loaded, con):
    assert loaded[0].files_duplicate == 1
    status = con.execute(
        "SELECT status FROM etl_file_manifest WHERE file_name = 'KIR_20261205_resend.csv'"
    ).fetchall()
    assert status == [("duplicate",)]


def test_breaking_drift_and_truncation_quarantine_files(loaded):
    reasons = loaded[0].quarantine_reasons
    assert reasons["ABB_20261212.csv"].startswith("control mismatch")
    assert all("fare_pence" in r for f, r in reasons.items() if f.startswith("HAL"))
    assert sorted(f for f in reasons if f.startswith("HAL"))[0] == "HAL_20261210.csv"


def test_additive_drift_is_recorded_and_file_still_loads(con):
    rows = con.execute(
        "SELECT COUNT(*) FROM etl_schema_change WHERE column_name='device_id' AND NOT is_breaking"
    ).fetchall()[0][0]
    assert rows == 8
    loaded = con.execute("SELECT status FROM etl_file_manifest WHERE file_name='KIR_20261207.csv'").fetchall()
    assert loaded == [("loaded",)]


def test_late_arriving_stops_become_inferred_then_complete(loaded, con):
    assert loaded[0].inferred_stops_created == 2
    assert loaded[0].inferred_stops_completed == 2
    rows = con.execute(
        "SELECT stop_code, stop_name, is_inferred FROM dim_stop WHERE inferred_at IS NOT NULL ORDER BY 1"
    ).fetchall()
    assert rows == [
        ("KIR901", "Kirkstall Vale Retail Park", False),
        ("KIR902", "Kirkstall Vale Hospital", False),
    ]


def test_no_orphan_facts(con):
    orphans = con.execute(
        """
        SELECT COUNT(*) FROM fact_ticket_sale f
        LEFT JOIN dim_stop b ON b.stop_key = f.board_stop_key
        LEFT JOIN dim_route r ON r.route_key = f.route_key
        LEFT JOIN dim_date d ON d.date_key = f.date_key
        WHERE b.stop_key IS NULL OR r.route_key IS NULL OR d.date_key IS NULL
        """
    ).fetchall()[0][0]
    assert orphans == 0


def test_rerun_is_idempotent(landing, loaded):
    again = run(landing, loaded[1])
    assert again.rows_loaded == 0 and again.files_loaded == 0
    assert again.files_skipped == 43


def test_incremental_runs_match_one_full_run(landing, loaded, tmp_path):
    db = tmp_path / "inc.duckdb"
    first = run(landing, db, through=__import__("datetime").date(2026, 12, 7))
    second = run(landing, db)
    assert first.days_processed == 7
    assert first.rows_loaded + second.rows_loaded == loaded[0].rows_loaded
    full, inc = connect(loaded[1]), connect(db)
    q = "SELECT SUM(fare_pence), COUNT(*) FROM fact_ticket_sale"
    assert full.execute(q).fetchall() == inc.execute(q).fetchall()
    full.close()
    inc.close()


def test_late_file_is_flagged(tmp_path):
    base = generate(tmp_path / "lake", seed=3)
    held = tmp_path / "held.csv"
    src = base / "landing" / "ABB" / "ABB_20261203.csv"
    shutil.move(src, held)
    db = tmp_path / "w.duckdb"
    run(base, db)
    shutil.move(held, src)
    summary = run(base, db)
    assert summary.late_files == ["ABB_20261203.csv"]
    assert summary.files_loaded == 1


def test_views_return_consistent_revenue(con):
    view_total = con.execute("SELECT SUM(revenue_gbp) FROM vw_daily_route_revenue").fetchall()[0][0]
    fact_total = con.execute("SELECT SUM(fare_pence) / 100.0 FROM fact_ticket_sale").fetchall()[0][0]
    assert round(view_total, 2) == round(fact_total, 2)
    shares = con.execute("SELECT SUM(share_pct) FROM vw_payment_mix").fetchall()[0][0]
    assert abs(shares - 100) < 0.5
    ranks = con.execute("SELECT COUNT(*) FROM vw_route_revenue_rank WHERE rank_in_depot = 1").fetchall()[0][0]
    assert ranks == 3


def test_generator_is_reproducible(tmp_path):
    a = generate(tmp_path / "a", seed=11)
    b = generate(tmp_path / "b", seed=11)
    f = "landing/HAL/HAL_20261202.csv"
    assert (a / f).read_bytes() == (b / f).read_bytes()


def test_cli_end_to_end(tmp_path, capsys):
    data, db = tmp_path / "data", tmp_path / "w.duckdb"
    assert main(["generate", "--out", str(data)]) == 0
    assert main(["run", "--data", str(data), "--db", str(db)]) == 0
    assert main(["report", "--db", str(db)]) == 0
    out = capsys.readouterr().out
    assert "File health by depot" in out and "KIR901" in out


def _query(db, sql):
    c = connect(db)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def test_any_fare_rename_is_quarantined_not_a_crash(tmp_path):
    base, db = generate(tmp_path / "lake", seed=3), tmp_path / "w.duckdb"
    f = base / "landing" / "ABB" / "ABB_20261202.csv"
    f.write_text(f.read_text().replace("fare_pence", "fare_amount", 1))
    summary = run(base, db)
    assert summary.quarantine_reasons[f.name] == "breaking schema change: removed fare_pence"
    assert summary.days_processed == 14


def test_tickets_repeated_across_files_are_rejected_with_a_reason(tmp_path):
    base, db = generate(tmp_path / "lake", seed=3), tmp_path / "w.duckdb"
    f = base / "landing" / "ABB" / "ABB_20261202.csv"
    resend = f.with_name("ABB_20261202_v2.csv")
    header, *rows = f.read_text().splitlines()
    resend.write_text("\n".join([header, *reversed(rows)]) + "\n")
    shutil.copyfile(f.with_suffix(".ctl.json"), resend.with_suffix(".ctl.json"))
    run(base, db)
    manifest = "SELECT rows_in, rows_loaded, rows_rejected FROM etl_file_manifest WHERE file_name = "
    first_loaded = _query(db, f"{manifest}'{f.name}'")[0][1]
    assert _query(db, f"{manifest}'{resend.name}'") == [(len(rows), 0, len(rows))]
    repeats = _query(
        db,
        "SELECT row_number, ticket_id FROM etl_rejected_row "
        f"WHERE file_name = '{resend.name}' AND reason = 'ticket_id already loaded from {f.name}'",
    )
    assert len(repeats) == first_loaded
    lines = resend.read_text().splitlines()
    assert all(lines[n - 1].startswith(f"{ticket},") for n, ticket in repeats)


def test_unknown_route_is_rejected_with_its_line_number(tmp_path):
    base, db = generate(tmp_path / "lake", seed=3), tmp_path / "w.duckdb"
    f = base / "landing" / "ABB" / "ABB_20261201.csv"
    lines = f.read_text().splitlines()
    cells = lines[5].split(",")
    cells[3] = "Z9"
    lines[5] = ",".join(cells)
    f.write_text("\n".join(lines) + "\n")
    run(base, db)
    rows = _query(
        db, "SELECT file_name, row_number, ticket_id FROM etl_rejected_row WHERE reason = 'unknown route_id'"
    )
    assert rows == [(f.name, 6, cells[0])]


def test_corrected_file_with_same_name_is_loaded(tmp_path):
    base, db = generate(tmp_path / "lake", seed=3), tmp_path / "w.duckdb"
    assert "ABB_20261212.csv" in run(base, db).quarantine_reasons
    f = base / "landing" / "ABB" / "ABB_20261212.csv"
    rows = f.read_text().splitlines()[1:]
    control = {"row_count": len(rows), "fare_total": sum(int(r.split(",")[7]) for r in rows)}
    f.with_suffix(".ctl.json").write_text(json.dumps(control))  # only the control file changes
    summary = run(base, db)
    assert (summary.files_loaded, summary.files_skipped) == (1, 42)

    hal = base / "landing" / "HAL" / "HAL_20261210.csv"
    header, *rows = hal.read_text().splitlines()
    fixed = [r.split(",") for r in rows]
    for r in fixed:
        r[7] = str(round(float(r[7]) * 100))
    hal.write_text("\n".join([header.replace("fare_gbp", "fare_pence"), *map(",".join, fixed)]) + "\n")
    control = {"row_count": len(fixed), "fare_total": sum(int(r[7]) for r in fixed)}
    hal.with_suffix(".ctl.json").write_text(json.dumps(control))
    assert run(base, db).files_loaded == 1
    assert _query(db, f"SELECT COUNT(*) FROM etl_schema_change WHERE file_name = '{hal.name}'") == [(0,)]


def test_file_health_separates_rejected_from_quarantined_rows(con):
    rejected, quarantined = con.execute(
        "SELECT SUM(rows_rejected), SUM(rows_quarantined) FROM vw_file_health"
    ).fetchall()[0]
    assert rejected == con.execute("SELECT COUNT(*) FROM etl_rejected_row").fetchall()[0][0]
    assert quarantined > 0

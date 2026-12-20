"""Builds docs/dashboard.html from the marts: one file, no server, no libraries.

The page adds up seconds for the line and weeks the reader chooses, using the same formulas as the
marts. Before writing, this script works the site OEE out from the exported rows and stops if it
differs from mart_oee_summary.
"""

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
LOSSES = {
    "breakdown_seconds": ("Breakdowns", "Availability"),
    "changeover_seconds": ("Changeovers", "Availability"),
    "waiting_seconds": ("Waiting", "Availability"),
    "minor_stop_seconds": ("Logged short stops", "Availability"),
    "uncoded_seconds": ("Not coded", "Availability"),
    "micro_stop_seconds": ("Micro-stops", "Performance"),
    "slow_running_seconds": ("Slow running", "Performance"),
    "startup_reject_seconds": ("Start-up rejects", "Quality"),
    "production_reject_seconds": ("Production rejects", "Quality"),
}


def export(con: duckdb.DuckDBPyConnection) -> dict:
    measures = ["planned_seconds", "run_seconds", "output_seconds", "good_seconds", *LOSSES]
    sums = ", ".join(f"round(sum({m}), 1) as {m}" for m in measures)
    weekly = con.execute(
        f"""
        select line_id, strftime(week_start, '%Y-%m-%d') as week, {sums},
            round(sum(good_seconds * ideal_units_per_second / original_units_per_second), 1)
                as like_for_like_seconds
        from marts.fct_shift_oee group by all order by all
        """
    )
    columns = [d[0] for d in weekly.description]
    rows = weekly.fetchall()
    stops = con.execute(
        """
        select stops.line_id, strftime(shifts.week_start, '%Y-%m-%d'), stops.reason_name,
            count(*), round(sum(stops.seconds) / 3600, 3)
        from marts.fct_stop as stops
        inner join marts.fct_shift_oee as shifts on stops.shift_key = shifts.shift_key
        where not stops.is_planned group by all order by all
        """
    ).fetchall()
    fill = {
        line: con.execute(
            """
            select strftime(checked_utc, '%Y-%m-%dT%H:%MZ'), round(mean_ml, 2), mean_signal,
                strftime(date_trunc('week', checked_utc), '%Y-%m-%d')
            from marts.mart_fill_control where line_id = ? order by checked_utc
            """,
            [line],
        ).fetchall()
        for (line,) in con.execute("select line_id from marts.dim_line order by 1").fetchall()
    }
    limits = con.execute(
        """
        select line_id, any_value(round(centre_ml, 3)), any_value(round(lower_limit_ml, 3)),
            any_value(round(upper_limit_ml, 3))
        from marts.mart_fill_control group by 1
        """
    ).fetchall()
    return {
        "lines": con.execute("select line_id, line_name from marts.dim_line order by 1").fetchall(),
        "columns": columns,
        "weekly": rows,
        "stops": stops,
        "fill": fill,
        "limits": {line: rest for line, *rest in limits},
        "losses": [[key, *label] for key, label in LOSSES.items()],
        "standard_changes": con.execute(
            "select line_id, strftime(changed_on, '%Y-%m-%d') from marts.mart_standard_change"
        ).fetchall(),
    }


def check(data: dict, con: duckdb.DuckDBPyConnection) -> None:
    good, planned = (data["columns"].index(c) for c in ("good_seconds", "planned_seconds"))
    exported = sum(r[good] for r in data["weekly"]) / sum(r[planned] for r in data["weekly"])
    (mart,) = con.execute("select oee from marts.mart_oee_summary where level = 'site'").fetchone()
    if abs(exported - mart) > 1e-6:
        raise SystemExit(f"The dashboard would show {exported:.6f}, the mart says {mart:.6f}")


def main() -> None:
    con = duckdb.connect(str(ROOT / "target" / "warehouse.duckdb"), read_only=True)
    data = export(con)
    check(data, con)
    template = (ROOT / "scripts" / "dashboard_template.html").read_text()
    page = template.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
    target = ROOT / "docs" / "dashboard.html"
    target.write_text(page)
    print(f"{target.relative_to(ROOT)}: {len(page) / 1024:.0f} KB")


if __name__ == "__main__":
    main()

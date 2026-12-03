"""Data-quality and reconciliation checks run after every build.

Structural checks prove the model is well formed (SCD2 intervals, one current row per
person); reconciliation checks prove the published numbers agree with an independent
calculation from the raw extracts."""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

from . import gpg
from .generator import Generated

ROUNDING = 0.1 + 1e-9


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


def _scalar(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchone()[0]


def structural(con: duckdb.DuckDBPyConnection) -> list[Check]:
    out = []
    dupes = _scalar(
        con,
        """
        SELECT count(*) FROM (
            SELECT employee_id, event_type, effective_date FROM stg_events
            GROUP BY ALL HAVING count(*) > 1)""",
    )
    out.append(
        Check("staging keeps one event per person, type and day", dupes == 0, f"{dupes} duplicates")
    )
    gaps = _scalar(
        con,
        """
        SELECT count(*) FROM (
            SELECT valid_to, lead(valid_from) OVER (PARTITION BY employee_id ORDER BY valid_from)
                AS next_from
            FROM dim_employee)
        WHERE next_from IS NOT NULL AND next_from <> valid_to + INTERVAL 1 DAY""",
    )
    out.append(
        Check(
            "SCD2 versions are contiguous and never overlap", gaps == 0, f"{gaps} broken intervals"
        )
    )
    current = _scalar(
        con,
        """
        SELECT count(*) FROM (SELECT employee_id FROM dim_employee
                              GROUP BY 1 HAVING count(*) FILTER (WHERE is_current) <> 1)""",
    )
    out.append(
        Check(
            "exactly one current version per employee", current == 0, f"{current} employees wrong"
        )
    )
    order = _scalar(
        con,
        """
        SELECT count(*) FROM fact_recruitment
        WHERE applied_at > screened_at OR screened_at > interviewed_at
           OR interviewed_at > offered_at OR offered_at > accepted_at
           OR accepted_at > started_at""",
    )
    out.append(
        Check(
            "recruitment stages happen in order", order == 0, f"{order} applications out of order"
        )
    )
    bad_rate = _scalar(
        con,
        """
        SELECT count(*) FROM mart_gpg_employee
        WHERE full_pay_relevant AND (hourly_rate IS NULL OR hourly_rate < 10)""",
    )
    out.append(
        Check(
            "full-pay hourly rates are at least £10", bad_rate == 0, f"{bad_rate} implausible rates"
        )
    )
    sizes = con.execute("""
        SELECT report_year, max(employees) - min(employees) FROM mart_gpg_quartiles
        GROUP BY 1 HAVING max(employees) - min(employees) > 1""").fetchall()
    out.append(Check("pay quartiles differ in size by at most one", not sizes, str(sizes)))
    rollup = _scalar(
        con,
        """
        SELECT count(*) FROM (
            SELECT month_start,
                   sum(headcount) FILTER (WHERE division <> 'Group') AS parts,
                   max(headcount) FILTER (WHERE division = 'Group') AS whole
            FROM mart_attrition_monthly GROUP BY 1) WHERE parts <> whole""",
    )
    out.append(
        Check(
            "division headcounts add up to the group in every month",
            rollup == 0,
            f"{rollup} months disagree",
        )
    )
    return out


def reconcile(con: duckdb.DuckDBPyConnection, data: Generated) -> list[Check]:
    out = []
    latest = con.execute("SELECT max(month_end) FROM dim_month").fetchone()[0]
    expected = len(gpg.employed_on(data, latest))
    actual = _scalar(
        con,
        f"""SELECT count(*) FROM fact_headcount_monthly
                             WHERE month_end = DATE '{latest}'""",
    )
    out.append(
        Check(
            f"headcount on {latest} matches the raw hire and leaver dates",
            expected == actual,
            f"warehouse {actual}, raw {expected}",
        )
    )
    total = _scalar(
        con,
        """SELECT headcount FROM mart_headcount_current
                           WHERE division = 'All divisions' AND grade_band = 'All grades'""",
    )
    out.append(
        Check(
            "dashboard headcount tile equals the snapshot fact",
            total == actual,
            f"tile {total}, fact {actual}",
        )
    )
    rows = con.execute("SELECT * FROM mart_gpg_summary ORDER BY report_year").df()
    quart = con.execute("SELECT report_year, quartile, pct_female FROM mart_gpg_quartiles").df()
    for row in rows.itertuples():
        ref = gpg.compute(data, int(row.report_year))
        sql_q = tuple(
            quart[quart.report_year == row.report_year].sort_values("quartile").pct_female.tolist()
        )
        # Both sides round to one decimal place, with different tie rules, so a published
        # figure may differ by one in the last digit; anything more is a real disagreement.
        close = [
            (ref.mean_gap_pct, row.mean_gap_pct),
            (ref.median_gap_pct, row.median_gap_pct),
            (ref.bonus_mean_gap_pct, row.bonus_mean_gap_pct),
            (ref.bonus_median_gap_pct, row.bonus_median_gap_pct),
            (ref.pct_male_bonus, row.pct_male_bonus),
            (ref.pct_female_bonus, row.pct_female_bonus),
            *zip(ref.quartile_pct_female, sql_q, strict=True),
        ]
        same = ref.full_pay_relevant == row.full_pay_relevant and all(
            abs(a - b) <= ROUNDING for a, b in close
        )
        out.append(
            Check(
                f"{row.report_year} gender pay gap matches the independent calculation",
                same,
                f"SQL mean {row.mean_gap_pct}/median {row.median_gap_pct}, pandas mean "
                f"{ref.mean_gap_pct}/median {ref.median_gap_pct}; quartiles {sql_q} vs "
                f"{ref.quartile_pct_female}",
            )
        )
    return out


def run_all(con: duckdb.DuckDBPyConnection, data: Generated) -> list[Check]:
    return structural(con) + reconcile(con, data)

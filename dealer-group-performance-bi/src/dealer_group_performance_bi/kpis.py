"""Read-only KPI queries over the reporting views."""

from __future__ import annotations

import duckdb
import pandas as pd


def scorecard(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Year scorecard: one row per site plus a ``Group`` total row last."""
    return con.execute("SELECT * FROM v_site_scorecard").df()


def monthly_sales(con: duckdb.DuckDBPyConnection, site: str | None = None) -> pd.DataFrame:
    """Units, target and gross by month and stock type, for one site or the whole group."""
    return con.execute(
        """
        SELECT month_start, stock_type, sum(units) AS units, sum(unit_target) AS unit_target,
               sum(total_gross) AS total_gross
        FROM v_site_month_sales
        WHERE $site IS NULL OR site_name = $site
        GROUP BY ALL ORDER BY month_start, stock_type
        """,
        {"site": site},
    ).df()


def used_margin_by_age(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Average used-car gross per unit by how long the car took to sell."""
    return con.execute(
        """
        SELECT age_band, count(*) AS units,
               round(avg(front_end_gross), 2) AS front_end_gpu,
               round(avg(total_gross), 2) AS total_gpu
        FROM v_vehicle_sale WHERE stock_type = 'used'
        GROUP BY age_band ORDER BY age_band
        """
    ).df()


def stock_ageing(con: duckdb.DuckDBPyConnection, week_end: str | None = None) -> pd.DataFrame:
    """Used stock count and value by site and age band at one week end (default: the last one)."""
    return con.execute(
        """
        WITH pick AS (SELECT coalesce($week_end::DATE, max(week_end)) AS w FROM v_used_stock_weekly)
        SELECT site_name, age_band, count(*) AS vehicles, round(sum(stock_value), 2) AS stock_value
        FROM v_used_stock_weekly, pick
        WHERE week_end = pick.w
        GROUP BY ALL ORDER BY site_name, age_band
        """,
        {"week_end": week_end},
    ).df()


def aged_stock_list(con: duckdb.DuckDBPyConnection, site: str, min_days: int = 90) -> pd.DataFrame:
    """Drill-down: the vehicles behind a site's aged stock at the latest week end, oldest first."""
    return con.execute(
        """
        SELECT registration_ref, make, segment, days_in_stock, round(stock_value, 2) AS stock_value
        FROM v_used_stock_weekly
        WHERE week_end = (SELECT max(week_end) FROM v_used_stock_weekly)
          AND site_name = $site AND days_in_stock >= $min_days
        ORDER BY days_in_stock DESC, registration_ref
        """,
        {"site": site, "min_days": min_days},
    ).df()


def workshop_by_site(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Efficiency, utilisation, productivity and absorption by site for the year."""
    return con.execute(
        """
        SELECT site_name,
               round(sum(hours_sold) / sum(hours_clocked), 4) AS efficiency,
               round(sum(hours_clocked) / sum(hours_attended), 4) AS utilisation,
               round(sum(hours_sold) / sum(hours_attended), 4) AS productivity,
               round(sum(aftersales_gross) / sum(overheads), 4) AS absorption
        FROM v_site_month_aftersales GROUP BY site_name ORDER BY site_name
        """
    ).df()


def technician_league(con: duckdb.DuckDBPyConnection, site: str) -> pd.DataFrame:
    """Drill-down: each technician's year at one site, ranked by productivity."""
    return con.execute(
        """
        SELECT tech_code, grade,
               round(sum(hours_sold) / sum(hours_clocked), 4) AS efficiency,
               round(sum(hours_clocked) / sum(hours_attended), 4) AS utilisation,
               round(sum(hours_sold) / sum(hours_attended), 4) AS productivity,
               rank() OVER (ORDER BY sum(hours_sold) / sum(hours_attended) DESC) AS productivity_rank
        FROM v_tech_month WHERE site_name = $site
        GROUP BY tech_code, grade ORDER BY productivity_rank, tech_code
        """,
        {"site": site},
    ).df()


def aged_stock_cost(con: duckdb.DuckDBPyConnection) -> dict[str, float]:
    """Gross given away on used cars that took 90+ days, vs what they would have made at the 0-59 day rate."""
    row = con.execute(
        """
        WITH fresh AS (
            SELECT avg(total_gross) AS gpu FROM v_vehicle_sale
            WHERE stock_type = 'used' AND age_band IN ('0-29', '30-59')
        )
        SELECT count(*) AS units, sum(fresh.gpu - total_gross) AS gross_lost
        FROM v_vehicle_sale, fresh
        WHERE stock_type = 'used' AND age_band = '90+'
        """
    ).fetchone()
    return {"units": int(row[0]), "gross_lost": round(float(row[1] or 0), 2)}

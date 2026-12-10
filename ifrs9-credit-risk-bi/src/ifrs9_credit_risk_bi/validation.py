"""Controls that run after every build. A failed control fails the build."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import duckdb
import pandas as pd

from .generator import Extracts
from .reference import expected_losses

PENNY = 0.01
DRIVERS = [
    *["new_lending", "repaid", "exposure", "stage_transfer", "risk_grade", "model_change"],
    *["economic_scenarios", "overlay", "written_off"],
]


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


def _value(con: duckdb.DuckDBPyConnection, sql: str) -> float:
    return con.execute(sql).fetchone()[0] or 0


def _no_rows(name: str, sql: str, what: str) -> Callable:
    def run(con, _) -> Check:
        count = int(_value(con, f"select count(*) from ({sql})"))
        return Check(name, count == 0, f"{count} {what}")

    return run


def _every_row_accounted_for(con, _) -> Check:
    raw = _value(con, "select count(*) from raw_ledger")
    kept = _value(con, "select count(*) from stg_ledger")
    refused = _value(con, "select count(*) from quarantine_ledger")
    replaced = _value(
        con,
        "select sum(n - 1) from (select count(*) as n from stg_ledger_checked"
        " where refused_because is null group by account_id, month_end)",
    )
    ok = raw == kept + refused + replaced
    return Check(
        "Every ledger row is kept, replaced or refused",
        ok,
        f"{raw:,.0f} = {kept:,.0f} kept + {replaced:,.0f} replaced + {refused:,.0f} refused",
    )


def _movement_adds_up(con, _) -> Check:
    total = " + ".join(DRIVERS)
    worst = _value(
        con, f"select max(abs(opening_ecl + {total} - closing_ecl)) from fct_ecl_movement"
    )
    return Check("Drivers explain each account's movement", worst < 1e-6, f"worst gap £{worst:.9f}")


def _movement_ties_to_position(con, _) -> Check:
    worst = _value(
        con,
        """
        with position as (
            select d.month_end, d.previous_month_end, p.brand, p.product, sum(total_ecl) as ecl
            from mart_position as p inner join dim_month as d using (month_end) group by all
        )
        select max(greatest(abs(m.closing_ecl - now.ecl), abs(m.opening_ecl - before.ecl)))
        from mart_movement as m
        inner join position as now using (month_end, brand, product)
        inner join position as before
            on now.previous_month_end = before.month_end
            and m.brand = before.brand and m.product = before.product
        """,
    )
    return Check("Opening and closing tie to the balance sheet", worst < PENNY, f"£{worst:.6f}")


def _general_ledger(con, _) -> Check:
    worst = _value(con, "select max(abs(unexplained)) from mart_gl_reconciliation")
    explained = _value(con, "select count(*) from mart_gl_reconciliation where explained <> 0")
    return Check(
        "Loans agree with the general ledger",
        worst < PENNY,
        f"largest unexplained £{worst:.2f}; {explained:.0f} documented difference",
    )


def _scenario_weights(con, _) -> Check:
    worst = _value(
        con,
        "select max(abs(w - 1)) from"
        " (select sum(weight) as w from raw_scenarios group by scenario_set)",
    )
    return Check("Scenario weights add up to one", worst < 1e-9, f"worst gap {worst:.1e}")


def _independent_calculation(con, extracts: Extracts) -> Check:
    months = [r[0] for r in con.execute("select month_end from dim_month order by 1").fetchall()]
    worst, stages, accounts = 0.0, 0, 0
    for month in (months[0], months[17], months[21], months[22], months[-1]):
        theirs = expected_losses(extracts, pd.Timestamp(month)).set_index("account_id")
        ours = (
            con.execute(
                "select account_id, stage, total_ecl from fct_account_month where month_end = ?",
                [month],
            )
            .df()
            .set_index("account_id")
            .reindex(theirs.index)
        )
        accounts += len(theirs)
        stages += int((ours["stage"] != theirs["stage"]).sum())
        worst = max(worst, float((ours["total_ecl"] - theirs["total_ecl"]).abs().max()))
    return Check(
        "An independent NumPy calculation agrees",
        stages == 0 and worst < 1e-4,
        f"{accounts:,} account-months, {stages} stage differences, worst £{worst:.7f}",
    )


CHECKS: list[Callable] = [
    _every_row_accounted_for,
    _no_rows(
        "One row per account and month",
        "select 1 from fct_account_month group by account_id, month_end having count(*) > 1",
        "duplicates",
    ),
    _no_rows(
        "No clean row is lost between staging and the snapshot",
        "select account_id, month_end from stg_ledger"
        " except select account_id, month_end from fct_account_month",
        "missing rows",
    ),
    _no_rows(
        "Allowance is between zero and the exposure",
        "select 1 from fct_account_month"
        " where modelled_ecl < 0 or modelled_ecl > balance + undrawn + 0.01",
        "rows outside",
    ),
    _no_rows(
        "Accounts 90 days late are in stage 3",
        "select 1 from fct_account_month where days_past_due >= 90 and stage <> 3",
        "exceptions",
    ),
    _no_rows(
        "Accounts 30 days late are not in stage 1",
        "select 1 from fct_account_month where days_past_due >= 30 and stage = 1",
        "exceptions",
    ),
    _no_rows(
        "Accounts that leave have a reason",
        "select 1 from fct_ecl_movement as m left join stg_event as e"
        " on m.account_id = e.account_id and m.month_end = e.event_month"
        " where m.closing_stage is null and e.event_type is null",
        "unexplained exits",
    ),
    _scenario_weights,
    _movement_adds_up,
    _movement_ties_to_position,
    _general_ledger,
    _independent_calculation,
]


def run_checks(con: duckdb.DuckDBPyConnection, extracts: Extracts) -> list[Check]:
    return [check(con, extracts) for check in CHECKS]

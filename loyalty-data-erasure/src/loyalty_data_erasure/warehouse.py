"""Silver and gold tables in DuckDB, built from bronze. They never hold a name or an address."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import duckdb

from .config import Lake
from .keystore import Keystore

SMALLEST_GROUP = 10
"""A total over fewer members than this is not published, because it could describe a person."""

SILVER = {
    "receipt": """
        select r.record_id, coalesce(p.canonical, r.subject_id) as member_id, r.created_at, r.store,
            r.items, r.total_pence
        from read_parquet('{files}/receipts/*.parquet') as r
        left join person as p on r.subject_id = p.subject_id
    """,
    "member": """
        select coalesce(p.canonical, m.subject_id) as member_id, min(m.created_at) as joined_at,
            arg_max(m.postcode_area, m.created_at) as postcode_area,
            arg_max(m.birth_year, m.created_at) // 10 * 10 as birth_decade, count(*) as sign_ups
        from read_parquet('{files}/profiles/*.parquet') as m
        left join person as p on m.subject_id = p.subject_id
        group by all
    """,
    "ticket": """
        select t.record_id, coalesce(p.canonical, t.subject_id) as member_id, t.created_at, t.topic,
            t.redacted
        from read_parquet('{files}/tickets/*.parquet') as t
        left join person as p on t.subject_id = p.subject_id
    """,
    "marketing_event": """
        select e.record_id, coalesce(p.canonical, e.subject_id) as member_id, e.created_at,
            e.campaign, e.event
        from read_parquet('{files}/marketing/*.parquet') as e
        left join person as p on e.subject_id = p.subject_id
    """,
}

GOLD = {
    "member_value": """
        select member_id, count(*) as visits, sum(total_pence) as spend_pence,
            max(created_at)::date as last_visit,
            ntile(5) over (order by sum(total_pence), member_id) as spend_fifth
        from receipt where member_id is not null group by member_id
    """,
    "area_month": f"""
        select date_trunc('month', r.created_at)::date as month, m.postcode_area,
            count(distinct r.member_id) as members,
            case when count(distinct r.member_id) >= {SMALLEST_GROUP} then sum(r.total_pence) end
                as spend_pence
        from receipt as r inner join member as m on r.member_id = m.member_id
        group by all
    """,
    "store_month": """
        select date_trunc('month', created_at)::date as month, store, count(*) as receipts,
            sum(total_pence) as sales_pence, count(member_id) as member_receipts
        from receipt group by all
    """,
}


def build(lake: Lake, keystore: Keystore, path: Path | None = None) -> None:
    """Builds into a new file and then swaps it in.

    A delete in DuckDB leaves the old values in free blocks of the file. A new file has no history,
    so the swap is part of the erasure and not only a convenience.
    """
    target = path or lake.warehouse
    fresh = target.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    with duckdb.connect(str(fresh)) as con:
        con.execute("create temp table person (subject_id varchar, canonical varchar)")
        if links := keystore.canonical():
            con.executemany("insert into person values (?, ?)", [*links.items()])
        for tables in (SILVER, GOLD):
            for name, query in tables.items():
                con.execute(f"create table {name} as {query.format(files=lake.bronze)}")
    fresh.replace(target)


def total_sales(path: Path) -> int:
    with duckdb.connect(str(path), read_only=True) as con:
        return con.execute("select sum(total_pence) from receipt").fetchone()[0]


def rows_of(path: Path, member_ids: Iterable[str]) -> int:
    """How many rows in any table still carry one of these ids."""
    ids = list(member_ids)
    with duckdb.connect(str(path), read_only=True) as con:
        tables = con.execute(
            "select table_name from information_schema.columns where column_name = 'member_id'"
        ).fetchall()
        return sum(
            con.execute(
                f"select count(*) from {t} where member_id in (select unnest(?))", [ids]
            ).fetchone()[0]
            for (t,) in tables
        )

"""DuckDB warehouse resource: schema, partition overwrite and content hashing."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

SCHEMA = """
create table if not exists bronze_orders (
    file_date date not null, event_id varchar not null, order_id varchar not null,
    order_date date not null, event_type varchar not null, event_ts timestamp not null,
    buyer_id varchar, currency varchar not null,
    lines struct(sku varchar, seller_id varchar, qty integer, unit_price decimal(12, 2))[]
);
create table if not exists bronze_returns (
    received_date date not null, return_id varchar not null, order_id varchar not null,
    sku varchar not null, qty integer not null, refund_amount decimal(12, 2) not null,
    currency varchar not null, reason varchar
);
create table if not exists bronze_catalogue (
    snapshot_date date not null, sku varchar not null, seller_id varchar not null,
    title varchar, category varchar not null, commission_rate decimal(5, 3) not null,
    list_price_gbp decimal(10, 2) not null
);
create table if not exists bronze_fx (
    month varchar not null, rate_date date not null, eur_gbp decimal(8, 4) not null
);
create table if not exists silver_order_lines (
    order_date date not null, order_id varchar not null, line_no integer not null,
    buyer_id varchar, currency varchar not null, sku varchar not null,
    seller_id varchar not null, qty integer not null, unit_price decimal(12, 2) not null,
    status varchar not null, last_event_ts timestamp not null
);
create table if not exists dim_product (
    sku varchar not null, seller_id varchar not null, category varchar not null,
    commission_rate decimal(5, 3) not null, valid_from date not null, valid_to date not null,
    is_current boolean not null
);
create table if not exists order_lines_gbp (
    order_date date not null, order_id varchar not null, line_no integer not null,
    seller_id varchar not null, sku varchar not null, category varchar not null,
    currency varchar not null, qty integer not null, unit_price decimal(12, 2) not null,
    fx_rate decimal(8, 4) not null, unit_price_gbp decimal(12, 2) not null,
    gross_gbp decimal(14, 2) not null, commission_rate decimal(5, 3) not null
);
create table if not exists returns_by_order_date (
    order_date date not null, order_id varchar not null, sku varchar not null,
    returned_qty integer not null, refund_gbp decimal(14, 2) not null, returns integer not null
);
create table if not exists quarantine_returns (
    order_date date not null, return_id varchar not null, reason varchar not null
);
create table if not exists seller_daily_sales (
    order_date date not null, seller_id varchar not null, orders integer not null,
    units integer not null, gross_gbp decimal(14, 2) not null,
    refunds_gbp decimal(14, 2) not null, net_gbp decimal(14, 2) not null,
    commission_gbp decimal(14, 2) not null, payout_gbp decimal(14, 2) not null
);
create table if not exists seller_monthly_statements (
    month varchar not null, seller_id varchar not null, active_days integer not null,
    gross_gbp decimal(14, 2) not null, refunds_gbp decimal(14, 2) not null,
    net_gbp decimal(14, 2) not null, commission_gbp decimal(14, 2) not null,
    payout_gbp decimal(14, 2) not null
);
create table if not exists gmv_rolling_7d (
    day date not null, gmv_gbp decimal(14, 2) not null, gmv_7d_gbp decimal(14, 2) not null,
    net_7d_gbp decimal(14, 2) not null, return_rate_7d double
);
create table if not exists marketplace_kpis (
    month varchar not null, gmv_gbp decimal(14, 2) not null, net_gbp decimal(14, 2) not null,
    commission_gbp decimal(14, 2) not null, take_rate double not null,
    return_rate double not null, active_sellers integer not null, top_category varchar
);
"""


class Warehouse:
    """One DuckDB connection; each step works on its own cursor.

    Writes to a partition happen in one transaction (delete the partition, insert it again), so
    a failed step leaves the previous version of the partition intact and reruns are idempotent.
    """

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self._con = duckdb.connect(self.path)
        self._con.execute(SCHEMA)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._con.close()

    def cursor(self) -> duckdb.DuckDBPyConnection:
        with self._lock:
            return self._con.cursor()

    @contextmanager
    def transaction(self) -> Iterator[duckdb.DuckDBPyConnection]:
        cur = self.cursor()
        cur.execute("begin transaction")
        try:
            yield cur
            cur.execute("commit")
        except BaseException:
            cur.execute("rollback")
            raise
        finally:
            cur.close()

    def scalar(self, sql: str, params: list | None = None):  # noqa: ANN201 - any SQL scalar
        cur = self.cursor()
        try:
            row = cur.execute(sql, params or []).fetchone()
            return row[0] if row else None
        finally:
            cur.close()

    def rows(self, sql: str, params: list | None = None) -> list[tuple]:
        cur = self.cursor()
        try:
            return cur.execute(sql, params or []).fetchall()
        finally:
            cur.close()

    def content_hash(self, table: str, where: str = "true", params: list | None = None) -> str:
        """Order-independent hash of a partition's rows: equal data gives an equal hash."""
        value = self.scalar(
            f"select coalesce(md5(string_agg(r, '|' order by r)), 'empty') "
            f"from (select cast(t as varchar) as r from {table} as t where {where})",
            params,
        )
        return hashlib.sha256(str(value).encode()).hexdigest()[:16]

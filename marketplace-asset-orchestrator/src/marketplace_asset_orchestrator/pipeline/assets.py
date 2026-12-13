"""Tidemark Market's seller payout pipeline, declared as partitioned assets.

bronze_orders  bronze_returns  bronze_catalogue  bronze_fx        (sources, one file each)
      |              |               |               |
silver_order_lines   |          dim_product (SCD2)    |
      \\______________|_______________|_______________/
                     |        order_lines_gbp
                     |        /
            returns_by_order_date
                      \\      /
                seller_daily_sales ---- gmv_rolling_7d
                      |
           seller_monthly_statements ---- marketplace_kpis
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from ..engine.assets import AssetContext, AssetGraph, CheckResult, Dep, FreshnessPolicy, Output
from ..engine.partitions import (
    AllPartitions,
    DailyPartitions,
    DaysOfMonth,
    DayWindow,
    Identity,
    MonthlyPartitions,
    MonthOfDay,
    Unpartitioned,
)
from .sources import START
from .warehouse import Warehouse

DAILY = DailyPartitions(START)
MONTHLY = MonthlyPartitions(START)
ORDER_EVENT_LATENESS_DAYS = 2
RETURN_WINDOW_DAYS = 30
POOL = "warehouse"


def _file_fingerprint(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _landed(folder: str, suffix: str):  # noqa: ANN202 - returns a fingerprint function
    """Fingerprint of the landing file for a partition, e.g. orders/2026-11-03.jsonl."""

    def fingerprint(ctx: AssetContext) -> str | None:
        return _file_fingerprint(_landing(ctx) / folder / f"{ctx.partition}{suffix}")

    return fingerprint


def _wh(ctx: AssetContext) -> Warehouse:
    return ctx.resources["warehouse"]


def _landing(ctx: AssetContext) -> Path:
    return Path(ctx.resources["landing"])


def _check(name: str, failures: int, detail: str, blocking: bool = True) -> CheckResult:
    return CheckResult(name, failures == 0, f"{failures} {detail}", blocking)


def _quoted(keys: list[str]) -> str:
    return ", ".join(f"'{date.fromisoformat(k).isoformat()}'" for k in keys) or "null"


def build_graph() -> AssetGraph:
    g = AssetGraph()

    # ------------------------------------------------------------------ bronze (sources)
    @g.asset(
        partitions=DAILY,
        pool=POOL,
        group="bronze",
        source_fingerprint=_landed("orders", ".jsonl"),
        description="Order events exactly as landed, one partition per landing file.",
    )
    def bronze_orders(ctx: AssetContext) -> Output:
        path = _landing(ctx) / "orders" / f"{ctx.partition}.jsonl"
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from bronze_orders where file_date = ?", [ctx.partition])
            cur.execute(
                f"""insert into bronze_orders
                select cast(? as date), event_id, order_id, cast(order_date as date), event_type,
                    cast(event_ts as timestamp), buyer_id, currency, lines
                from read_json('{path}', format = 'newline_delimited', columns = {{
                    event_id: 'varchar', order_id: 'varchar', order_date: 'varchar',
                    event_type: 'varchar', event_ts: 'varchar', buyer_id: 'varchar',
                    currency: 'varchar',
                    lines: 'struct(sku varchar, seller_id varchar, qty integer,
                                   unit_price decimal(12, 2))[]'
                }})""",
                [ctx.partition],
            )
            rows = cur.execute(
                "select count(*) from bronze_orders where file_date = ?", [ctx.partition]
            ).fetchone()[0]
        return Output(rows=rows)

    @g.asset(
        partitions=DAILY,
        pool=POOL,
        group="bronze",
        source_fingerprint=_landed("returns", ".csv"),
        description="Returns received on the day (for orders placed up to 30 days before).",
    )
    def bronze_returns(ctx: AssetContext) -> Output:
        path = _landing(ctx) / "returns" / f"{ctx.partition}.csv"
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from bronze_returns where received_date = ?", [ctx.partition])
            cur.execute(
                f"""insert into bronze_returns
                select cast(? as date), return_id, order_id, sku, qty, refund_amount, currency,
                    reason
                from read_csv('{path}', header = true, columns = {{
                    return_id: 'varchar', order_id: 'varchar', sku: 'varchar', qty: 'integer',
                    refund_amount: 'decimal(12, 2)', currency: 'varchar', reason: 'varchar'
                }})""",
                [ctx.partition],
            )
            rows = cur.execute(
                "select count(*) from bronze_returns where received_date = ?", [ctx.partition]
            ).fetchone()[0]
        return Output(rows=rows)

    @g.asset(
        partitions=DAILY,
        pool=POOL,
        group="bronze",
        source_fingerprint=_landed("catalogue", ".parquet"),
        description="Daily full snapshot of the product catalogue.",
    )
    def bronze_catalogue(ctx: AssetContext) -> Output:
        path = _landing(ctx) / "catalogue" / f"{ctx.partition}.parquet"
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from bronze_catalogue where snapshot_date = ?", [ctx.partition])
            cur.execute(
                "insert into bronze_catalogue "
                f"select cast(? as date), * from read_parquet('{path}')",
                [ctx.partition],
            )
        return Output(
            rows=_wh(ctx).scalar(
                "select count(*) from bronze_catalogue where snapshot_date = ?", [ctx.partition]
            )
        )

    @g.asset(
        partitions=MONTHLY,
        pool=POOL,
        group="bronze",
        source_fingerprint=_landed("fx", ".json"),
        description="EUR to GBP daily rates; the current month's file grows every day.",
    )
    def bronze_fx(ctx: AssetContext) -> Output:
        path = _landing(ctx) / "fx" / f"{ctx.partition}.json"
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from bronze_fx where month = ?", [ctx.partition])
            cur.execute(
                f"""insert into bronze_fx
                select ?, cast(e.key as date), cast(e.value as decimal(8, 4))
                from read_json('{path}', columns = {{rates: 'map(varchar, double)'}}) as j,
                    unnest(map_entries(j.rates)) as u(e)""",
                [ctx.partition],
            )
        return Output(
            rows=_wh(ctx).scalar("select count(*) from bronze_fx where month = ?", [ctx.partition])
        )

    # ------------------------------------------------------------------ silver
    @g.asset(
        partitions=DAILY,
        deps=(Dep("bronze_orders", DayWindow(forward=ORDER_EVENT_LATENESS_DAYS)),),
        pool=POOL,
        group="silver",
        code_version="2",
        description=(
            "Order lines for orders placed on the day: re-sent events dropped, the latest event "
            "per order wins (updates and cancellations land up to 2 days late)."
        ),
    )
    def silver_order_lines(ctx: AssetContext) -> Output:
        files = _quoted(ctx.upstream["bronze_orders"])
        day = ctx.partition
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from silver_order_lines where order_date = ?", [day])
            cur.execute(
                f"""insert into silver_order_lines
                with events as (
                    select distinct on (event_id) *
                    from bronze_orders
                    where file_date in ({files}) and order_date = cast(? as date)
                    order by event_id, file_date
                ),
                latest as (
                    select * from events
                    qualify row_number() over (
                        partition by order_id
                        order by event_ts desc,
                            case event_type when 'cancelled' then 0 when 'updated' then 1 else 2 end
                    ) = 1
                )
                select l.order_date, l.order_id, u.line_no, l.buyer_id, l.currency,
                    u.line.sku, u.line.seller_id, u.line.qty, u.line.unit_price,
                    case when l.event_type = 'cancelled' then 'cancelled' else 'open' end,
                    l.event_ts
                from latest as l,
                    unnest(l.lines) with ordinality as u(line, line_no)""",
                [day],
            )
        wh = _wh(ctx)
        where, params = "order_date = cast(? as date)", [day]
        dupes = wh.scalar(
            f"select count(*) - count(distinct (order_id, line_no)) from silver_order_lines "
            f"where {where}",
            params,
        )
        bad_qty = wh.scalar(
            f"select count(*) from silver_order_lines where {where} and qty <= 0", params
        )
        outliers = wh.scalar(
            f"""select count(*) from silver_order_lines as s
            join (select sku, max(list_price_gbp) as p from bronze_catalogue group by sku) as c
                using (sku)
            where s.{where} and s.currency = 'GBP' and s.unit_price > 5 * c.p""",
            params,
        )
        return Output(
            rows=wh.scalar(f"select count(*) from silver_order_lines where {where}", params),
            content_hash=wh.content_hash("silver_order_lines", where, params),
            checks=[
                _check("unique_order_line", dupes, "duplicate order lines"),
                _check("positive_quantity", bad_qty, "lines with qty <= 0"),
                _check("price_outlier", outliers, "GBP lines priced over 5x list", blocking=False),
            ],
        )

    @g.asset(
        partitions=Unpartitioned(),
        deps=(Dep("bronze_catalogue", AllPartitions()),),
        pool=POOL,
        group="silver",
        description=(
            "Product dimension, SCD Type 2 over the daily catalogue snapshots: a new version only "
            "when seller, category or commission changes."
        ),
    )
    def dim_product(ctx: AssetContext) -> Output:
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from dim_product")
            cur.execute(
                """insert into dim_product
                with changes as (
                    select sku, seller_id, category, commission_rate, snapshot_date,
                        lag(seller_id || '|' || category || '|' || commission_rate)
                            over (partition by sku order by snapshot_date) as previous
                    from bronze_catalogue
                ),
                versions as (
                    select sku, seller_id, category, commission_rate, snapshot_date as valid_from
                    from changes
                    where previous is null
                        or previous <> seller_id || '|' || category || '|' || commission_rate
                )
                select sku, seller_id, category, commission_rate,
                    case when row_number() over (partition by sku order by valid_from) = 1
                        then date '1900-01-01' else valid_from end,
                    coalesce(lead(valid_from) over (partition by sku order by valid_from),
                             date '9999-12-31'),
                    lead(valid_from) over (partition by sku order by valid_from) is null
                from versions"""
            )
        wh = _wh(ctx)
        overlaps = wh.scalar(
            """select count(*) from dim_product as a join dim_product as b
               on a.sku = b.sku and a.valid_from < b.valid_from and b.valid_from < a.valid_to
               and a.valid_to <> b.valid_from"""
        )
        return Output(
            rows=wh.scalar("select count(*) from dim_product"),
            content_hash=wh.content_hash("dim_product"),
            checks=[_check("no_overlapping_versions", overlaps, "overlapping SCD2 versions")],
        )

    @g.asset(
        partitions=DAILY,
        deps=(
            Dep("silver_order_lines", Identity()),
            Dep("bronze_fx", MonthOfDay()),
            Dep("dim_product", AllPartitions()),
        ),
        pool=POOL,
        group="gold",
        description="Open order lines in GBP at the order date's rate, with the commission rate "
        "in force on the order date (point-in-time join to the SCD2 dimension).",
    )
    def order_lines_gbp(ctx: AssetContext) -> Output:
        day = ctx.partition
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from order_lines_gbp where order_date = ?", [day])
            cur.execute(
                """insert into order_lines_gbp
                select s.order_date, s.order_id, s.line_no, s.seller_id, s.sku, p.category,
                    s.currency, s.qty, s.unit_price, f.rate,
                    cast(round(s.unit_price * f.rate, 2) as decimal(12, 2)),
                    cast(round(s.qty * s.unit_price * f.rate, 2) as decimal(14, 2)),
                    p.commission_rate
                from silver_order_lines as s
                inner join (
                    select rate_date, eur_gbp as rate, 'EUR' as currency from bronze_fx
                    union all
                    select cast(? as date), 1.0, 'GBP'
                ) as f on f.currency = s.currency and f.rate_date = s.order_date
                inner join dim_product as p
                    on p.sku = s.sku and s.order_date >= p.valid_from and s.order_date < p.valid_to
                where s.order_date = cast(? as date) and s.status = 'open'""",
                [day, day],
            )
        wh = _wh(ctx)
        where, params = "order_date = cast(? as date)", [day]
        expected = wh.scalar(
            f"select count(*) from silver_order_lines where {where} and status = 'open'", params
        )
        got = wh.scalar(f"select count(*) from order_lines_gbp where {where}", params)
        return Output(
            rows=got,
            content_hash=wh.content_hash("order_lines_gbp", where, params),
            checks=[
                _check(
                    "every_line_priced",
                    expected - got,
                    "open lines without an FX rate or product version",
                )
            ],
        )

    @g.asset(
        partitions=DAILY,
        deps=(
            Dep("bronze_returns", DayWindow(forward=RETURN_WINDOW_DAYS)),
            Dep("order_lines_gbp", Identity()),
            Dep("silver_order_lines", Identity()),
        ),
        pool=POOL,
        group="gold",
        description="Valid returns for orders placed on the day, whenever they were received. "
        "Invalid ones (unknown or cancelled order, more units than bought) are quarantined.",
    )
    def returns_by_order_date(ctx: AssetContext) -> Output:
        day = ctx.partition
        files = _quoted(ctx.upstream["bronze_returns"])
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from returns_by_order_date where order_date = ?", [day])
            cur.execute("delete from quarantine_returns where order_date = ?", [day])
            cur.execute(
                f"""create temp table r as
                with returns as (
                    select distinct on (return_id) *
                    from bronze_returns where received_date in ({files})
                    order by return_id, received_date
                ),
                lines as (
                    select order_id, sku, sum(qty) as qty, max(status) as status,
                        max(currency) as currency
                    from silver_order_lines where order_date = cast(? as date)
                    group by order_id, sku
                ),
                rates as (
                    select order_id, sku, max(fx_rate) as fx_rate
                    from order_lines_gbp where order_date = cast(? as date)
                    group by order_id, sku
                )
                select r.return_id, r.order_id, r.sku, r.qty, r.refund_amount, x.fx_rate,
                    case
                        when l.order_id is null then null
                        when l.status = 'cancelled' then 'order_cancelled'
                        when sum(r.qty) over (partition by r.order_id, r.sku) > l.qty
                            then 'more_units_than_bought'
                        when x.fx_rate is null then 'no_price'
                    end as problem,
                    l.order_id is not null as belongs_here
                from returns as r
                left join lines as l on l.order_id = r.order_id and l.sku = r.sku
                left join rates as x on x.order_id = r.order_id and x.sku = r.sku""",
                [day, day],
            )
            cur.execute(
                """insert into quarantine_returns
                select cast(? as date), return_id, problem from r
                where belongs_here and problem is not null""",
                [day],
            )
            cur.execute(
                """insert into returns_by_order_date
                select cast(? as date), order_id, sku, sum(qty),
                    cast(round(sum(refund_amount * fx_rate), 2) as decimal(14, 2)), count(*)
                from r where belongs_here and problem is null
                group by order_id, sku""",
                [day],
            )
            cur.execute("drop table r")
        wh = _wh(ctx)
        where, params = "order_date = cast(? as date)", [day]
        quarantined = wh.scalar(f"select count(*) from quarantine_returns where {where}", params)
        return Output(
            rows=wh.scalar(f"select count(*) from returns_by_order_date where {where}", params),
            content_hash=wh.content_hash("returns_by_order_date", where, params),
            metadata={"quarantined": quarantined},
            checks=[
                _check("returns_quarantined", quarantined, "returns quarantined", blocking=False)
            ],
        )

    @g.asset(
        partitions=DAILY,
        deps=(Dep("order_lines_gbp", Identity()), Dep("returns_by_order_date", Identity())),
        pool=POOL,
        group="gold",
        freshness=FreshnessPolicy(deadline_hour=6),
        description="Per seller and order date: gross, refunds, net, commission on net, payout.",
    )
    def seller_daily_sales(ctx: AssetContext) -> Output:
        day = ctx.partition
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from seller_daily_sales where order_date = ?", [day])
            cur.execute(
                """insert into seller_daily_sales
                with sales as (
                    select seller_id, count(distinct order_id) as orders, sum(qty) as units,
                        sum(gross_gbp) as gross,
                        sum(gross_gbp * commission_rate) as commission_on_gross
                    from order_lines_gbp where order_date = cast(? as date)
                    group by seller_id
                ),
                refunds as (
                    select o.seller_id, sum(r.refund_gbp) as refunds,
                        sum(r.refund_gbp * o.commission_rate) as commission_refunded
                    from returns_by_order_date as r
                    join (select distinct order_id, sku, seller_id, commission_rate
                          from order_lines_gbp where order_date = cast(? as date)) as o
                        using (order_id, sku)
                    where r.order_date = cast(? as date)
                    group by o.seller_id
                ),
                joined as (
                    select s.seller_id, s.orders, s.units, s.gross,
                        coalesce(f.refunds, 0) as refunds,
                        s.commission_on_gross - coalesce(f.commission_refunded, 0) as commission
                    from sales as s left join refunds as f using (seller_id)
                )
                select cast(? as date), seller_id, orders, units, round(gross, 2),
                    round(refunds, 2), round(gross - refunds, 2), round(commission, 2),
                    round(gross - refunds, 2) - round(commission, 2)
                from joined""",
                [day, day, day, day],
            )
        wh = _wh(ctx)
        where, params = "order_date = cast(? as date)", [day]
        negative = wh.scalar(
            f"select count(*) from seller_daily_sales where {where} and net_gbp < 0", params
        )
        return Output(
            rows=wh.scalar(f"select count(*) from seller_daily_sales where {where}", params),
            content_hash=wh.content_hash("seller_daily_sales", where, params),
            checks=[_check("net_not_negative", negative, "sellers with negative net sales")],
        )

    @g.asset(
        partitions=MONTHLY,
        deps=(Dep("seller_daily_sales", DaysOfMonth()),),
        pool=POOL,
        group="gold",
        description="Monthly seller statements: what Tidemark owes each maker.",
    )
    def seller_monthly_statements(ctx: AssetContext) -> Output:
        month = ctx.partition
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from seller_monthly_statements where month = ?", [month])
            cur.execute(
                """insert into seller_monthly_statements
                select ?, seller_id, count(*), sum(gross_gbp), sum(refunds_gbp), sum(net_gbp),
                    sum(commission_gbp), sum(payout_gbp)
                from seller_daily_sales where strftime(order_date, '%Y-%m') = ?
                group by seller_id""",
                [month, month],
            )
        wh = _wh(ctx)
        gap = wh.scalar(
            """select abs(coalesce((select sum(payout_gbp) from seller_monthly_statements
                                    where month = ?), 0)
                        - coalesce((select sum(payout_gbp) from seller_daily_sales
                                    where strftime(order_date, '%Y-%m') = ?), 0))""",
            [month, month],
        )
        return Output(
            rows=wh.scalar(
                "select count(*) from seller_monthly_statements where month = ?", [month]
            ),
            content_hash=wh.content_hash("seller_monthly_statements", "month = ?", [month]),
            checks=[CheckResult("reconciles_to_daily", gap == 0, f"payout difference £{gap}")],
        )

    @g.asset(
        partitions=DAILY,
        deps=(Dep("seller_daily_sales", DayWindow(back=6)),),
        pool=POOL,
        group="gold",
        description="Marketplace GMV and return rate over a trailing seven days.",
    )
    def gmv_rolling_7d(ctx: AssetContext) -> Output:
        day = ctx.partition
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from gmv_rolling_7d where day = ?", [day])
            cur.execute(
                """insert into gmv_rolling_7d
                select cast(? as date),
                    coalesce(sum(gross_gbp) filter (where order_date = cast(? as date)), 0),
                    coalesce(sum(gross_gbp), 0), coalesce(sum(net_gbp), 0),
                    sum(refunds_gbp) / nullif(sum(gross_gbp), 0)
                from seller_daily_sales
                where order_date between cast(? as date) - 6 and cast(? as date)""",
                [day, day, day, day],
            )
        wh = _wh(ctx)
        return Output(rows=1, content_hash=wh.content_hash("gmv_rolling_7d", "day = ?", [day]))

    @g.asset(
        partitions=Unpartitioned(),
        deps=(
            Dep("seller_monthly_statements", AllPartitions()),
            Dep("order_lines_gbp", AllPartitions()),
        ),
        pool=POOL,
        group="gold",
        description="Month-level marketplace KPIs for the board pack.",
    )
    def marketplace_kpis(ctx: AssetContext) -> Output:
        with _wh(ctx).transaction() as cur:
            cur.execute("delete from marketplace_kpis")
            cur.execute(
                """insert into marketplace_kpis
                with top as (
                    select strftime(order_date, '%Y-%m') as month, category,
                        sum(gross_gbp) as gross
                    from order_lines_gbp
                    group by strftime(order_date, '%Y-%m'), category
                    qualify row_number() over (partition by month order by gross desc) = 1
                )
                select s.month, sum(s.gross_gbp), sum(s.net_gbp), sum(s.commission_gbp),
                    sum(s.commission_gbp) / sum(s.net_gbp),
                    sum(s.refunds_gbp) / sum(s.gross_gbp),
                    count(*) filter (where s.net_gbp > 0), any_value(t.category)
                from seller_monthly_statements as s left join top as t using (month)
                group by s.month order by s.month"""
            )
        wh = _wh(ctx)
        return Output(
            rows=wh.scalar("select count(*) from marketplace_kpis"),
            content_hash=wh.content_hash("marketplace_kpis"),
        )

    return g

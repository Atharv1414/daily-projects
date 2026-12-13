import json
import shutil
from datetime import date
from decimal import Decimal

from conftest import SMALL_UNTIL

from marketplace_asset_orchestrator.cli import main
from marketplace_asset_orchestrator.engine.automation import tick
from marketplace_asset_orchestrator.pipeline.sources import generate
from marketplace_asset_orchestrator.project import Project


def test_backfill_is_complete_and_idempotent(built):
    assert len(built.plan()) == 0
    statuses = [
        built.resolver().status(a, k) for a in built.graph.names for k in built.resolver().keys(a)
    ]
    assert statuses and not any(s.stale or s.unavailable for s in statuses)


def test_silver_drops_resent_events_and_applies_late_updates(built):
    wh = built.warehouse
    raw_events = wh.scalar("select count(*) from bronze_orders")
    distinct_events = wh.scalar("select count(distinct event_id) from bronze_orders")
    assert raw_events > distinct_events  # re-sent duplicates exist in bronze
    placed = wh.scalar(
        "select count(distinct order_id) from bronze_orders where order_date < ?",
        [SMALL_UNTIL.isoformat()],
    )
    in_silver = wh.scalar(
        "select count(distinct order_id) from silver_order_lines where order_date < ?",
        [SMALL_UNTIL.isoformat()],
    )
    assert placed == in_silver
    # Every order whose latest event is a cancellation is cancelled in silver.
    cancelled = wh.scalar(
        """select count(*) from (
             select order_id, arg_max(event_type, event_ts) as last
             from bronze_orders group by order_id) where last = 'cancelled'"""
    )
    assert cancelled == wh.scalar(
        "select count(distinct order_id) from silver_order_lines where status = 'cancelled'"
    )
    assert cancelled > 0


def test_payouts_reconcile_from_lines_to_statements(built):
    wh = built.warehouse
    daily = wh.rows(
        "select sum(gross_gbp), sum(refunds_gbp), sum(commission_gbp), "
        "sum(payout_gbp) from seller_daily_sales"
    )[0]
    monthly = wh.rows(
        "select sum(gross_gbp), sum(refunds_gbp), sum(commission_gbp), "
        "sum(payout_gbp) from seller_monthly_statements"
    )[0]
    assert daily == monthly
    gross_lines = wh.scalar("select sum(gross_gbp) from order_lines_gbp")
    assert daily[0] == gross_lines
    refunds = wh.scalar("select sum(refund_gbp) from returns_by_order_date")
    assert abs(daily[1] - refunds) <= Decimal("0.01") * wh.scalar(
        "select count(*) from seller_daily_sales"
    )
    assert daily[3] == daily[0] - daily[1] - daily[2]


def test_eur_lines_use_the_order_date_rate(built):
    rows = built.warehouse.rows(
        """select o.unit_price, o.fx_rate, o.unit_price_gbp, f.eur_gbp
           from order_lines_gbp as o join bronze_fx as f on f.rate_date = o.order_date
           where o.currency = 'EUR' limit 50"""
    )
    assert rows
    for price, rate, gbp, fx in rows:
        assert rate == fx
        assert gbp == round(price * rate, 2)


def test_commission_is_point_in_time_from_the_scd2_dimension(built):
    wh = built.warehouse
    changed = wh.rows("""select sku from dim_product group by sku having count(*) > 1 limit 20""")
    assert changed, "the 15 October catalogue change should create second versions"
    mismatches = wh.scalar(
        """select count(*) from order_lines_gbp as o
           join dim_product as p on p.sku = o.sku
             and o.order_date >= p.valid_from and o.order_date < p.valid_to
           where o.commission_rate <> p.commission_rate"""
    )
    assert mismatches == 0
    before = wh.scalar(
        """select count(distinct commission_rate) from order_lines_gbp
           where sku in (select sku from dim_product group by sku having count(*) > 1)"""
    )
    assert before >= 2


def test_invalid_returns_are_quarantined_not_refunded(built):
    wh = built.warehouse
    assert wh.scalar("select count(*) from quarantine_returns") > 0
    over = wh.scalar(
        """select count(*) from returns_by_order_date as r
           join (select order_id, sku, sum(qty) as qty from silver_order_lines
                 group by all) as l using (order_id, sku)
           where r.returned_qty > l.qty"""
    )
    assert over == 0


def test_new_day_replans_only_the_affected_partitions(built, small_landing, tmp_path):
    shutil.rmtree(built.landing)
    generate(built.landing, date(2026, 10, 18), orders_per_day=120)
    plan = built.plan()
    by_asset = {}
    for s in plan.steps:
        by_asset.setdefault(s.asset, []).append(s.partition)
    assert by_asset["bronze_orders"] == ["2026-10-18"]
    assert by_asset["bronze_fx"] == ["2026-10"]  # the month-to-date file grew
    assert set(by_asset["silver_order_lines"]) == {"2026-10-16", "2026-10-17", "2026-10-18"}
    _, result = tick(
        built.graph,
        built.catalog,
        built.default_as_of(),
        built.resources,
        executor_options={"pools": {"warehouse": 1}},
    )
    assert result.ok
    assert result.count("cutoff") > 0
    assert len(built.plan()) == 0


def test_corrected_file_reruns_its_window_and_nothing_unaffected(built):
    path = built.landing / "orders" / "2026-10-10.jsonl"
    lines = path.read_text().splitlines()
    event = json.loads(lines[0])
    event["lines"][0]["unit_price"] = round(event["lines"][0]["unit_price"] + 1, 2)
    lines[0] = json.dumps(event, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n")
    plan = built.plan()
    unconditional = {(s.asset, s.partition) for s in plan.steps if not s.conditional}
    assert unconditional == {("bronze_orders", "2026-10-10")}
    # The file can hold late events for the two previous days, so their silver may change too;
    # until bronze is rebuilt that is only a possibility (conditional steps).
    silver = {s.partition for s in plan.steps if s.asset == "silver_order_lines"}
    assert silver == {"2026-10-08", "2026-10-09", "2026-10-10"}
    plan, result = built.materialise()
    assert result.ok
    ran = {(r.asset, r.partition) for r in result.results if r.status == "success"}
    assert ("seller_daily_sales", event["order_date"]) in ran
    assert ("seller_daily_sales", "2026-10-03") not in ran
    assert result.count("cutoff") > 0


def test_forced_rebuild_produces_identical_content_hashes(built):
    before = built.catalog.all_current()
    _, result = built.materialise(select="silver_order_lines+", force=True)
    assert result.ok
    after = built.catalog.all_current()
    for key, version in before.items():
        assert after[key].data_version == version.data_version, key


def test_cli_generate_status_plan_and_query(tmp_path, capsys):
    root = str(tmp_path / "cli")
    assert (
        main(["--root", root, "generate", "--until", "2026-10-03", "--orders-per-day", "40"]) == 0
    )
    assert main(["--root", root, "materialise", "--select", "+seller_daily_sales"]) == 0
    assert main(["--root", root, "status"]) == 0
    out = capsys.readouterr().out
    assert "seller_daily_sales" in out
    assert main(["--root", root, "plan"]) == 0
    assert (
        main(
            [
                "--root",
                root,
                "query",
                "select count(*) from seller_daily_sales where payout_gbp < 0",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.strip().endswith("0")
    project = Project.open(root)
    try:
        assert {s.asset for s in project.plan().steps} >= {"seller_monthly_statements"}
    finally:
        project.close()

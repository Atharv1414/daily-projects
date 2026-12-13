from datetime import UTC, date, datetime

import pytest
from conftest import AS_OF, ConcurrencyProbe, Toy

from marketplace_asset_orchestrator.engine.assets import (
    AssetDef,
    AssetGraph,
    Dep,
    FreshnessPolicy,
    GraphError,
    Output,
)
from marketplace_asset_orchestrator.engine.automation import freshness_report
from marketplace_asset_orchestrator.engine.catalog import Catalog
from marketplace_asset_orchestrator.engine.executor import Executor
from marketplace_asset_orchestrator.engine.lineage import mermaid
from marketplace_asset_orchestrator.engine.partitions import DailyPartitions, Identity
from marketplace_asset_orchestrator.engine.planner import build_plan
from marketplace_asset_orchestrator.engine.status import (
    CODE_CHANGED,
    MISSING,
    SOURCE_CHANGED,
    UPSTREAM_CHANGED,
    UPSTREAM_STALE,
    StatusResolver,
)


def noop(ctx):
    return Output()


def test_graph_rejects_cycles_unknown_deps_and_duplicates():
    g = AssetGraph()
    g.add(AssetDef("a", noop, deps=(Dep("b", Identity()),)))
    g.add(AssetDef("b", noop, deps=(Dep("a", Identity()),)))
    with pytest.raises(GraphError, match="cycle"):
        g.topo_order()
    g2 = AssetGraph()
    g2.asset(deps=(Dep("missing", Identity()),))(noop)
    with pytest.raises(GraphError, match="unknown"):
        g2.topo_order()
    g3 = AssetGraph()
    g3.asset()(noop)
    with pytest.raises(GraphError, match="duplicate"):
        g3.asset()(noop)


def test_selection_operators(toy):
    assert toy.graph.select("doubled") == ["doubled"]
    assert toy.graph.select("doubled+") == ["doubled", "monthly_total"]
    assert toy.graph.select("+doubled") == ["source", "doubled"]
    assert toy.graph.select("*") == ["source", "doubled", "monthly_total"]


def test_first_run_builds_everything_and_second_run_nothing(toy):
    plan, result = toy.run()
    assert len(plan) == 5 + 5 + 1
    assert all(MISSING in s.reasons for s in plan.steps)
    assert not any(s.conditional for s in plan.steps)
    assert result.ok and result.count("success") == 11
    plan2, _ = toy.run()
    assert len(plan2) == 0
    assert plan2.up_to_date == 11


def test_source_change_propagates_but_cuts_off_when_output_is_identical(toy):
    toy.run()
    # 3 * 2 % 7 = 6 and 10 * 2 % 7 = 6: a different input that gives the same output.
    toy.files["2026-10-03"] = "10"
    status = toy.resolver().status("source", "2026-10-03")
    assert status.reasons == (SOURCE_CHANGED,)
    assert toy.resolver().status("monthly_total", "2026-10").reasons == (UPSTREAM_STALE,)
    before = dict(toy.calls)
    plan, result = toy.run()
    assert [s.asset for s in plan.steps] == ["source", "doubled", "monthly_total"]
    assert plan.steps[-1].conditional
    assert result.count("cutoff") == 1
    assert toy.calls["monthly_total"] == before["monthly_total"]


def test_without_early_cutoff_everything_downstream_reruns():
    toy = Toy(early_cutoff=False)
    toy.run()
    toy.files["2026-10-03"] = "10"
    _, result = toy.run()
    assert result.count("cutoff") == 0
    assert result.count("success") == 3


def test_real_change_reaches_the_monthly_total(toy):
    toy.run()
    toy.files["2026-10-02"] = "3"
    _, result = toy.run()
    assert result.count("success") == 3
    assert toy.store[("monthly_total", "2026-10")] == sum(
        int(toy.files[k]) * 2 % 7 for k in sorted(toy.files)
    )


def test_code_version_bump_marks_only_that_asset_and_downstream(toy):
    toy.run()
    toy.graph["doubled"].code_version = "2"
    r = toy.resolver()
    assert {r.status("doubled", k).reasons for k in r.keys("doubled")} == {(CODE_CHANGED,)}
    assert not r.status("source", "2026-10-01").stale
    assert r.status("monthly_total", "2026-10").conditional
    _, result = toy.run()
    assert result.count("success") == 5 and result.count("cutoff") == 1


def test_missing_source_file_makes_partition_and_dependants_unavailable(toy):
    del toy.files["2026-10-04"]
    plan, result = toy.run()
    assert ("source", "2026-10-04") in plan.unavailable
    assert ("doubled", "2026-10-04") in plan.unavailable
    assert result.count("success") == 8  # 4 sources + 4 doubled, monthly blocked


def test_new_partition_in_window_marks_dependant_upstream_changed(toy):
    toy.run()
    toy.files["2026-10-06"] = "6"
    r = toy.resolver(date(2026, 10, 7))
    assert r.status("monthly_total", "2026-10").reasons == (UPSTREAM_CHANGED, UPSTREAM_STALE)
    assert r.status("doubled", "2026-10-06").reasons == (MISSING, UPSTREAM_STALE)
    assert not r.status("doubled", "2026-10-05").stale


def test_transient_failures_are_retried_with_exponential_backoff(toy):
    toy.fail["2026-10-02"] = 2
    _, result = toy.run(backoff_seconds=0.5)
    assert result.ok
    assert toy.sleeps == [0.5, 1.0]
    step = next(r for r in result.results if r.partition == "2026-10-02" and r.asset == "doubled")
    assert step.attempts == 3


def test_permanent_failure_skips_dependants_and_rerun_resumes(toy):
    toy.fail["2026-10-02"] = 5
    _, result = toy.run()
    assert result.count("failed") == 1
    assert result.count("skipped") == 1  # the monthly total
    assert toy.catalog.current("monthly_total", "2026-10") is None
    toy.fail["2026-10-02"] = 0
    plan, result = toy.run()
    assert [(s.asset, s.partition) for s in plan.steps] == [
        ("doubled", "2026-10-02"),
        ("monthly_total", "2026-10"),
    ]
    assert result.ok


def test_blocking_check_failure_keeps_old_version_and_blocks_dependants(toy):
    toy.run()
    old = toy.catalog.current("doubled", "2026-10-01")
    toy.check_ok = False
    toy.files["2026-10-01"] = "2"
    _, result = toy.run()
    assert result.count("check_failed") == 1
    assert result.count("skipped") == 1
    assert toy.catalog.current("doubled", "2026-10-01") == old


def test_force_rebuilds_targets_but_not_fresh_upstream(toy):
    toy.run()
    plan, _ = toy.run(select="doubled", force=True)
    assert {s.asset for s in plan.steps} == {"doubled"}
    assert all(s.reasons == ("forced",) for s in plan.steps)


def _probe_graph(pool: str | None):
    probe = ConcurrencyProbe()
    g = AssetGraph()
    start = date(2026, 10, 1)
    g.add(AssetDef("a", probe, DailyPartitions(start), pool=pool))
    g.add(AssetDef("b", probe, DailyPartitions(start), deps=(Dep("a", Identity()),), pool=pool))
    return g, probe


@pytest.mark.parametrize(
    ("pool", "limit", "max_peak"), [(None, None, 4), ("db", 1, 1), ("db", 2, 2)]
)
def test_pools_cap_concurrency_and_dependencies_are_respected(pool, limit, max_peak):
    g, probe = _probe_graph(pool)
    catalog = Catalog()
    plan = build_plan(StatusResolver(g, catalog, AS_OF), g.select("*"))
    pools = {pool: limit} if pool else {}
    result = Executor(g, catalog, AS_OF, max_workers=4, pools=pools).run(plan)
    assert result.ok
    assert probe.peak <= max_peak
    if pool is None:
        assert probe.peak > 1
    for (asset, part), (start, _) in probe.spans.items():
        if asset == "b":
            assert start >= probe.spans[("a", part)][1]


def test_freshness_report_only_after_deadline():
    g = AssetGraph()
    g.add(
        AssetDef(
            "daily",
            noop,
            DailyPartitions(date(2026, 10, 1)),
            freshness=FreshnessPolicy(deadline_hour=6),
        )
    )
    catalog = Catalog()
    early = datetime(2026, 10, 6, 5, 0, tzinfo=UTC)
    late = datetime(2026, 10, 6, 7, 0, tzinfo=UTC)
    assert freshness_report(g, catalog, AS_OF, early, {}) == []
    (violation,) = freshness_report(g, catalog, AS_OF, late, {})
    assert (violation.asset, violation.partition, violation.problem) == (
        "daily",
        "2026-10-05",
        "never built",
    )


def test_catalog_history_and_mermaid(toy):
    toy.run()
    toy.files["2026-10-01"] = "8"
    toy.run()
    history = toy.catalog.history("doubled", "2026-10-01")
    assert [h[1] for h in history] == ["success", "success"]
    text = mermaid(toy.graph, toy.resolver())
    assert "source -->|same day| doubled" in text
    assert "doubled -->|days of month| monthly_total" in text
    assert "5 fresh / 0 stale" in text

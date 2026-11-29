"""Integration tests: real feeds from the generator, a real DuckDB warehouse, the full pipeline."""

from datetime import date
from pathlib import Path

import pytest

from property_listings_entity_resolution import warehouse
from property_listings_entity_resolution.blocking import candidate_pairs
from property_listings_entity_resolution.config import Settings
from property_listings_entity_resolution.evaluate import exact_key_baseline, read_truth, score
from property_listings_entity_resolution.generator import generate
from property_listings_entity_resolution.ingest import Rejected, read_file
from property_listings_entity_resolution.pipeline import run_all, run_day


@pytest.fixture(scope="module")
def feeds(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("feeds")
    generate(out, properties=600, days=3, seed=3)
    return out


@pytest.fixture(scope="module")
def built(feeds, tmp_path_factory):
    settings = Settings(warehouse=tmp_path_factory.mktemp("wh") / "w.duckdb", feeds_dir=feeds)
    con = warehouse.connect(settings.warehouse)
    stats = run_all(con, feeds, settings)
    return con, settings, stats


def test_readers_quarantine_broken_rows(feeds):
    for name in ("homefinder.csv", "nestwise.jsonl", "agent.xml"):
        items = list(read_file(feeds / "day=01" / name, date(2025, 11, 3)))
        rejected = [i for i in items if isinstance(i, Rejected)]
        if name == "agent.xml":
            assert not rejected
        else:
            assert len(rejected) == 2, name
            assert all(r.reason for r in rejected)


def test_corrupt_xml_is_quarantined_not_fatal(tmp_path):
    bad = tmp_path / "agent.xml"
    bad.write_text("<feed><property ref='x'>")
    items = list(read_file(bad, date(2025, 11, 3)))
    assert len(items) == 1 and isinstance(items[0], Rejected)


def test_unknown_file_is_refused(tmp_path):
    with pytest.raises(ValueError):
        list(read_file(tmp_path / "rightmove.csv", date(2025, 11, 3)))


def test_blocking_keeps_nearly_all_true_pairs(built, feeds):
    import itertools

    truth = read_truth(feeds / "truth.csv")
    con, _, _ = built
    listings = warehouse.current_listings(con)
    pairs, stats = candidate_pairs(list(listings.values()), 400, 6)
    by_property: dict[int, list[str]] = {}
    for lid in listings:
        by_property.setdefault(truth[lid], []).append(lid)
    true_pairs = {
        tuple(sorted(p)) for ids in by_property.values() for p in itertools.combinations(ids, 2)
    }
    completeness = len(true_pairs & pairs) / len(true_pairs)
    all_pairs = len(listings) * (len(listings) - 1) / 2
    assert completeness > 0.97
    assert stats.pairs < all_pairs * 0.05  # at least a 95% reduction


def test_incremental_blocking_only_touches_new(feeds):
    con = warehouse.connect(":memory:")
    run_day(con, feeds / "day=01", Settings(warehouse=Path(":memory:"), feeds_dir=feeds))
    listings = list(warehouse.current_listings(con).values())
    new = {listings[0].listing_id}
    pairs, _ = candidate_pairs(listings, 400, 6, only_involving=new)
    assert pairs and all(new & set(p) for p in pairs)


def test_pipeline_beats_exact_key_baseline(built, feeds):
    con, _, _ = built
    truth = read_truth(feeds / "truth.csv")
    predicted = dict(
        con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
    )
    model = score(predicted, truth)
    baseline = score(exact_key_baseline(warehouse.current_listings(con)), truth)
    assert model.pairwise_f1 > baseline.pairwise_f1
    assert model.bcubed_f1 > 0.95
    assert model.pairwise_recall > baseline.pairwise_recall


def test_every_current_listing_has_one_entity_and_gold_matches(built):
    con, _, _ = built
    listings, mapped, gold_count, entity_count = con.execute(
        "select (select count(*) from silver_listing where is_current), "
        "(select count(distinct listing_id) from entity_map where is_current), "
        "(select count(*) from gold_property), "
        "(select count(distinct entity_id) from entity_map where is_current)"
    ).fetchone()
    assert listings == mapped
    assert gold_count == entity_count
    dupes = con.execute(
        "select count(*) from (select listing_id from entity_map where is_current group by 1 "
        "having count(*) > 1)"
    ).fetchone()[0]
    assert dupes == 0


def test_quarantine_and_change_history(built):
    con, _, stats = built
    assert (
        sum(s.rejected for s in stats)
        == con.execute("select count(*) from quarantine").fetchone()[0]
        == 12
    )
    # Price cuts appear as closed SCD2 versions in silver and as events in the price history view.
    closed = con.execute("select count(*) from silver_listing where not is_current").fetchone()[0]
    assert closed > 0
    assert (
        con.execute("select count(*) from gold_price_event").fetchone()[0]
        > con.execute("select count(*) from gold_property").fetchone()[0]
    )


def test_rerun_is_idempotent(built, feeds):
    con, settings, _ = built
    before = con.execute("select count(*), sum(listing_count) from gold_property").fetchone()
    ids_before = dict(
        con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
    )
    again = run_day(con, feeds / "day=03", settings)
    assert (again.files_loaded, again.files_skipped, again.new_listings) == (0, 3, 0)
    assert (
        con.execute("select count(*), sum(listing_count) from gold_property").fetchone() == before
    )
    assert (
        dict(
            con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
        )
        == ids_before
    )


def test_entity_ids_are_stable_across_runs(feeds, tmp_path):
    settings = Settings(warehouse=tmp_path / "w.duckdb", feeds_dir=feeds)
    con = warehouse.connect(settings.warehouse)
    run_day(con, feeds / "day=01", settings)
    first = dict(
        con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
    )
    run_day(con, feeds / "day=02", settings)
    second = dict(
        con.execute("select listing_id, entity_id from entity_map where is_current").fetchall()
    )
    changed = {v for k, v in first.items() if second[k] != v}
    explained = {
        other
        for (other,) in con.execute(
            "select other_entity_id from entity_lineage where event in ('merge', 'split')"
        ).fetchall()
    }
    # Ids only change through a recorded merge or split, never silently.
    assert changed <= explained
    assert sum(second[k] == v for k, v in first.items()) / len(first) > 0.8


def test_failed_run_rolls_back(feeds, tmp_path, monkeypatch):
    settings = Settings(warehouse=tmp_path / "w.duckdb", feeds_dir=feeds)
    con = warehouse.connect(settings.warehouse)
    run_day(con, feeds / "day=01", settings)
    counts = con.execute(
        "select (select count(*) from ingest_file), (select count(*) from run_log)"
    ).fetchone()

    def boom(*_args, **_kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr("property_listings_entity_resolution.pipeline.golden_record", boom)
    with pytest.raises(RuntimeError):
        run_day(con, feeds / "day=02", settings)
    assert (
        con.execute(
            "select (select count(*) from ingest_file), (select count(*) from run_log)"
        ).fetchone()
        == counts
    )


def test_migrations_are_applied_once(tmp_path):
    path = tmp_path / "w.duckdb"
    warehouse.connect(path).close()
    con = warehouse.connect(path)
    assert con.execute("select count(*) from schema_version").fetchone()[0] == len(
        warehouse.MIGRATIONS
    )


def test_scores_on_a_toy_example():
    truth = {"a": 1, "b": 1, "c": 2, "d": 2}
    perfect = score({"a": "x", "b": "x", "c": "y", "d": "y"}, truth)
    assert perfect.pairwise_f1 == perfect.bcubed_f1 == 1.0
    lumped = score({k: "x" for k in truth}, truth)
    assert lumped.pairwise_recall == 1.0 and lumped.pairwise_precision == pytest.approx(2 / 6)

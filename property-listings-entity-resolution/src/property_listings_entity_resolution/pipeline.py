"""The daily run: ingest → validate → normalise → detect changes → block → match → cluster →
assign stable ids → survivorship → gold. Each stage is a function; run_day wires them together
inside one warehouse transaction, so a failed run leaves the previous state untouched.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

from . import warehouse
from .blocking import candidate_pairs
from .clustering import cluster
from .config import Settings
from .entities import assign, members_by_entity
from .generator import FEED_START
from .ingest import Rejected, read_file
from .matching import Model, fit, score
from .models import Listing, RawListing
from .normalise import to_listing
from .similarity import compare
from .survivorship import golden_record

log = logging.getLogger(__name__)


@dataclass
class RunStats:
    run_id: int
    folder: str
    files_loaded: int = 0
    files_skipped: int = 0
    accepted: int = 0
    rejected: int = 0
    new_listings: int = 0
    changed_listings: int = 0
    unchanged_listings: int = 0
    candidate_pairs: int = 0
    matches: int = 0
    reviews: int = 0
    clusters_split: int = 0
    entities: int = 0
    merges: int = 0
    splits: int = 0
    model_refit: bool = False
    seconds: dict[str, float] = field(default_factory=dict)


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def row_hash(x: Listing) -> str:
    key = "|".join(
        str(v)
        for v in (
            x.flat,
            x.house_number,
            x.house_name,
            x.street,
            x.town,
            x.postcode,
            x.price_pence,
            x.bedrooms,
            x.property_type.value,
            x.status,
        )
    )
    return hashlib.md5(key.encode(), usedforsecurity=False).hexdigest()


class Timer:
    def __init__(self, stats: RunStats, stage: str) -> None:
        self.stats, self.stage = stats, stage

    def __enter__(self) -> None:
        self.start = time.perf_counter()

    def __exit__(self, *_: object) -> None:
        self.stats.seconds[self.stage] = round(time.perf_counter() - self.start, 3)


def _ingest(
    con: duckdb.DuckDBPyConnection, folder: Path, feed_date: date, stats: RunStats
) -> list[RawListing]:
    accepted: list[RawListing] = []
    for path in sorted(folder.iterdir()):
        if path.name not in ("homefinder.csv", "nestwise.jsonl", "agent.xml"):
            continue
        digest = file_hash(path)
        if con.execute("select 1 from ingest_file where sha256 = ?", [digest]).fetchone():
            stats.files_skipped += 1  # the same bytes were loaded before: rerunning is a no-op
            continue
        good, bad = [], []
        for item in read_file(path, feed_date):
            (bad if isinstance(item, Rejected) else good).append(item)
        if good:
            con.executemany(
                "insert into bronze_listing values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        stats.run_id,
                        r.source.value,
                        r.source_id,
                        r.feed_date,
                        r.address,
                        r.postcode,
                        r.price_pence,
                        r.bedrooms,
                        r.property_type,
                        r.agent_name,
                        r.status,
                        None,
                    )
                    for r in good
                ],
            )
        if bad:
            con.executemany(
                "insert into quarantine values (?, ?, ?, ?, ?, ?)",
                [(stats.run_id, b.source.value, b.file, b.line, b.reason, b.payload) for b in bad],
            )
        con.execute(
            "insert into ingest_file (sha256, path, run_id, accepted, rejected) values (?, ?, "
            "?, ?, ?)",
            [digest, str(path), stats.run_id, len(good), len(bad)],
        )
        stats.files_loaded += 1
        stats.accepted += len(good)
        stats.rejected += len(bad)
        accepted.extend(good)
    return accepted


def _apply_changes(
    con: duckdb.DuckDBPyConnection, raws: list[RawListing], day: date, stats: RunStats
) -> set[str]:
    """SCD2 on silver_listing: a changed row closes the old version and opens a new one."""
    latest: dict[str, Listing] = {}
    for raw in raws:
        listing = to_listing(raw)
        latest[listing.listing_id] = listing  # duplicates within a file: last one wins
    current = dict(
        con.execute("select listing_id, row_hash from silver_listing where is_current").fetchall()
    )
    hashes = {k: row_hash(v) for k, v in latest.items()}
    new = [v for k, v in latest.items() if k not in current]
    changed = [v for k, v in latest.items() if k in current and current[k] != hashes[k]]
    stats.new_listings, stats.changed_listings = len(new), len(changed)
    stats.unchanged_listings = len(latest) - len(new) - len(changed)
    if changed:
        con.execute("create temp table if not exists _changed (listing_id varchar)")
        con.execute("delete from _changed")
        con.executemany("insert into _changed values (?)", [(x.listing_id,) for x in changed])
        con.execute(
            "update silver_listing set valid_to = ?, is_current = false "
            "where is_current and listing_id in (select listing_id from _changed)",
            [day],
        )
    rows = warehouse.listing_rows(new + changed, hashes, day)
    if rows:
        con.executemany(
            "insert into silver_listing values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?)",
            rows,
        )
    # Only address-like changes need re-matching; a price change alone does not move a listing.
    return {x.listing_id for x in new} | {x.listing_id for x in changed}


def _load_model(con: duckdb.DuckDBPyConnection) -> Model | None:
    meta = con.execute("select prior from model_meta").fetchone()
    if not meta:
        return None
    return Model.from_rows(
        con.execute("select field, level, m, u from model_param").fetchall(), meta[0]
    )


def _save_model(con: duckdb.DuckDBPyConnection, model: Model, run_id: int, pairs: int) -> None:
    con.execute("delete from model_param")
    con.execute("delete from model_meta")
    con.executemany("insert into model_param values (?, ?, ?, ?)", model.to_rows())
    con.execute("insert into model_meta values (?, ?, ?)", [model.prior, run_id, pairs])


def run_day(
    con: duckdb.DuckDBPyConnection, folder: Path, settings: Settings, refit: bool = False
) -> RunStats:
    run_id = con.execute("select coalesce(max(run_id), 0) + 1 from run_log").fetchone()[0]
    # Folders are named day=NN; the CSV feed carries no date of its own, so the folder decides it.
    feed_date = FEED_START + timedelta(days=int(folder.name.split("=")[-1]) - 1)
    stats = RunStats(run_id, folder.name)
    started = datetime.now()
    con.execute("begin")
    try:
        with Timer(stats, "ingest"):
            raws = _ingest(con, folder, feed_date, stats)
        with Timer(stats, "normalise+cdc"):
            touched = _apply_changes(con, raws, feed_date, stats)
        listings = warehouse.current_listings(con)

        model = _load_model(con)
        fitted_on = (con.execute("select pairs from model_meta").fetchone() or [0])[0]
        # Refit when the data has more than doubled since the model was fitted: early runs see
        # too few listings for EM to learn stable m-probabilities.
        refit = refit or (model is not None and len(listings) > 2 * fitted_on)
        with Timer(stats, "blocking"):
            # First run (or refit): compare everything. Later runs: only pairs that touch a new
            # or changed row.
            only = None if model is None or refit else touched
            pairs, block_stats = candidate_pairs(
                list(listings.values()),
                settings.max_block_size,
                settings.sorted_neighbourhood_window,
                only,
            )
        stats.candidate_pairs = len(pairs)
        with Timer(stats, "compare"):
            comparisons = [compare(listings[a], listings[b]) for a, b in sorted(pairs)]
        if model is None or refit:
            with Timer(stats, "em"):
                model = fit(list(listings.values()), comparisons, settings.em_iterations)
            _save_model(con, model, run_id, len(listings))
            stats.model_refit = True
        with Timer(stats, "score"):
            results = score(model, comparisons, settings.match_threshold, settings.review_threshold)
        stats.matches = sum(r.decision == "match" for r in results)
        stats.reviews = sum(r.decision == "review" for r in results)
        keep = [
            (r.left, r.right, r.weight, r.decision, run_id)
            for r in results
            if r.decision != "non_match"
        ]
        if keep:
            con.execute(
                "create temp table if not exists _edges as select * from match_edge limit 0"
            )
            con.execute("delete from _edges")
            con.executemany("insert into _edges values (?, ?, ?, ?, ?)", keep)
            con.execute(
                "delete from match_edge where (left_id, right_id) in (select left_id, right_id "
                "from _edges)"
            )
            con.execute("insert into match_edge select * from _edges")

        with Timer(stats, "cluster"):
            edges = con.execute(
                "select left_id, right_id, weight from match_edge where decision = 'match'"
            ).fetchall()
            clusters, stats.clusters_split = cluster(listings.keys(), edges, listings)
            previous = dict(
                con.execute(
                    "select listing_id, entity_id from entity_map where is_current"
                ).fetchall()
            )
            assignment = assign(
                clusters,
                previous,
                lambda: f"P{con.execute('select nextval(?)', ['entity_seq']).fetchone()[0]:07d}",
            )
            _write_entity_map(con, assignment.entity_of, previous, run_id)
            con.executemany(
                "insert into entity_lineage values (?, ?, ?, ?)",
                [(run_id, e, a, b) for e, a, b in assignment.events if e != "new"]
                or [(run_id, "none", "", None)],
            )
        stats.merges = sum(e[0] == "merge" for e in assignment.events)
        stats.splits = sum(e[0] == "split" for e in assignment.events)

        with Timer(stats, "gold"):
            groups = members_by_entity(assignment.entity_of)
            gold = [
                golden_record(eid, [listings[i] for i in ids], settings.source_trust)
                for eid, ids in groups.items()
            ]
            stats.entities = warehouse.write_gold(con, gold)

        con.execute(
            "insert into run_log values (?, ?, ?, ?, ?)",
            [run_id, folder.name, started, datetime.now(), json.dumps(stats.__dict__, default=str)],
        )
        con.execute("commit")
    except Exception:
        con.execute("rollback")
        raise
    log.info("run %d %s: %s", run_id, folder.name, stats)
    return stats


def _write_entity_map(
    con: duckdb.DuckDBPyConnection, entity_of: dict[str, str], previous: dict[str, str], run_id: int
) -> None:
    moved = [k for k, v in entity_of.items() if k in previous and previous[k] != v]
    fresh = [(k, v, run_id, None, True) for k, v in entity_of.items() if previous.get(k) != v]
    if moved:
        con.execute("create temp table if not exists _moved (listing_id varchar)")
        con.execute("delete from _moved")
        con.executemany("insert into _moved values (?)", [(m,) for m in moved])
        con.execute(
            "update entity_map set to_run = ?, is_current = false "
            "where is_current and listing_id in (select listing_id from _moved)",
            [run_id],
        )
    if fresh:
        con.executemany("insert into entity_map values (?, ?, ?, ?, ?)", fresh)


def run_all(con: duckdb.DuckDBPyConnection, feeds: Path, settings: Settings) -> list[RunStats]:
    folders = sorted(p for p in feeds.iterdir() if p.is_dir() and p.name.startswith("day="))
    return [run_day(con, folder, settings) for folder in folders]

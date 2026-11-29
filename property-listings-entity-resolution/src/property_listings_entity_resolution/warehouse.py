"""DuckDB storage: bronze (as received), silver (normalised, with history), gold (golden records).

Schema changes are applied as numbered migrations recorded in schema_version, so an existing
warehouse is upgraded in place rather than rebuilt.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from pathlib import Path

import duckdb

from .models import GoldenRecord, Listing, PropertyType, Source

MIGRATIONS: list[str] = [
    """
    create table ingest_file (
        sha256 varchar primary key, path varchar not null, run_id integer not null,
        accepted integer not null, rejected integer not null,
        loaded_at timestamp default current_timestamp
    );
    create table bronze_listing (
        run_id integer, source varchar, source_id varchar, feed_date date, address varchar,
        postcode varchar, price_pence bigint, bedrooms integer, property_type varchar,
        agent_name varchar, status varchar, row_hash varchar
    );
    create table quarantine (
        run_id integer, source varchar, file varchar, line integer, reason varchar, payload varchar
    );
    create table silver_listing (
        listing_id varchar, source varchar, feed_date date, flat varchar, house_number varchar,
        house_name varchar, street varchar, town varchar, postcode varchar, price_pence bigint,
        bedrooms integer, property_type varchar, status varchar, description varchar,
        row_hash varchar, valid_from date, valid_to date, is_current boolean
    );
    create table match_edge (
        left_id varchar, right_id varchar, weight double, decision varchar, run_id integer,
        primary key (left_id, right_id)
    );
    create table model_param (field varchar, level integer, m double, u double);
    -- pairs holds the number of listings the model was fitted on; it drives automatic refits.
    create table model_meta (prior double, fitted_run integer, pairs integer);
    create table entity_map (
        listing_id varchar, entity_id varchar, from_run integer, to_run integer, is_current boolean
    );
    create table entity_lineage (
        run_id integer, event varchar, entity_id varchar, other_entity_id varchar
    );
    create table gold_property (
        entity_id varchar primary key, address varchar, postcode varchar, bedrooms integer,
        property_type varchar, asking_price_pence bigint, status varchar, first_seen date,
        last_seen date, sources varchar, listing_count integer, provenance json
    );
    create table run_log (
        run_id integer primary key, feed_folder varchar, started_at timestamp,
        finished_at timestamp,
        stats json
    );
    create sequence entity_seq start 1;
    """,
    # v2: price history is derived from silver history; a view keeps it always in step.
    """
    create view gold_price_event as
    select m.entity_id, s.feed_date, s.price_pence, s.source, s.listing_id
    from silver_listing as s
    join entity_map as m on m.listing_id = s.listing_id and m.is_current
    qualify s.price_pence is distinct from lag(s.price_pence) over (
        partition by m.entity_id order by s.feed_date, s.listing_id
    );
    """,
]


def connect(path: Path | str) -> duckdb.DuckDBPyConnection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute("create table if not exists schema_version (version integer)")
    current = con.execute("select coalesce(max(version), 0) from schema_version").fetchone()[0]
    for version, sql in enumerate(MIGRATIONS, start=1):
        if version > current:
            con.execute("begin")
            con.execute(sql)
            con.execute("insert into schema_version values (?)", [version])
            con.execute("commit")
    return con


def listing_rows(listings: Iterable[Listing], hashes: dict[str, str], day: date) -> list[tuple]:
    return [
        (
            x.listing_id,
            x.source.value,
            x.feed_date,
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
            x.description,
            hashes[x.listing_id],
            day,
            None,
            True,
        )
        for x in listings
    ]


def current_listings(con: duckdb.DuckDBPyConnection) -> dict[str, Listing]:
    rows = con.execute(
        "select listing_id, source, feed_date, flat, house_number, house_name, street, town, "
        "postcode, "
        "price_pence, bedrooms, property_type, status, description from silver_listing where "
        "is_current"
    ).fetchall()
    return {
        r[0]: Listing(
            r[0],
            Source(r[1]),
            r[2],
            r[3],
            r[4],
            r[5],
            r[6],
            r[7],
            r[8],
            r[9],
            r[10],
            PropertyType(r[11]),
            r[12],
            r[13],
        )
        for r in rows
    }


def write_gold(con: duckdb.DuckDBPyConnection, records: Iterable[GoldenRecord]) -> int:
    import json

    rows = [
        (
            g.entity_id,
            g.address,
            g.postcode,
            g.bedrooms,
            g.property_type.value,
            g.asking_price_pence,
            g.status,
            g.first_seen,
            g.last_seen,
            ",".join(g.sources),
            g.listing_count,
            json.dumps(g.provenance),
        )
        for g in records
    ]
    con.execute("delete from gold_property")
    if rows:
        con.executemany(
            "insert into gold_property values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows
        )
    return len(rows)

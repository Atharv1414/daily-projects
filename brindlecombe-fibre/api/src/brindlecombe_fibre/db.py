"""Schema, ordered migrations and engine creation. Runs on MySQL 8.4 and on SQLite.

The rules that matter when two requests race live in the database itself:

* one active pledge per premise: ``UNIQUE(active_premise_id)``, where the column holds the
  premise id while the pledge is active and NULL once withdrawn (MySQL has no partial
  indexes, but both engines allow many NULLs in a unique index);
* an area cannot record more pledges than it has premises (CHECK);
* a build month cannot be overbooked (CHECK booked <= capacity);
* an area's "confirmed" event happens once (UNIQUE(area_id, kind) on area_events).
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import StaticPool

metadata = MetaData()

schema_migrations = Table(
    "schema_migrations",
    metadata,
    Column("version", Integer, primary_key=True, autoincrement=False),
    Column("name", String(80), nullable=False),
)

areas = Table(
    "areas",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("code", String(8), nullable=False, unique=True),
    Column("name", String(60), nullable=False),
    Column("blurb", String(240), nullable=False),
    Column("rural", Integer, nullable=False),
    Column("shape", String(400), nullable=False),  # SVG polygon points on the town map
    Column("label_x", Integer, nullable=False),
    Column("label_y", Integer, nullable=False),
    Column("build_cost_pence", BigInteger, nullable=False),
    Column("premises_count", Integer, nullable=False),
    Column("pledged_count", Integer, nullable=False, server_default="0"),
    Column("pledged_monthly_pence", BigInteger, nullable=False, server_default="0"),
    Column("voucher_pence", BigInteger, nullable=False, server_default="0"),
    Column("status", String(10), nullable=False, server_default="gathering"),
    Column("confirmed_on", Date, nullable=True),
    Column("build_month", String(7), nullable=True),
    CheckConstraint("pledged_count between 0 and premises_count", name="ck_areas_pledged"),
    CheckConstraint("status in ('gathering', 'confirmed', 'live')", name="ck_areas_status"),
    CheckConstraint("build_cost_pence > 0", name="ck_areas_cost"),
)

streets = Table(
    "streets",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("area_id", Integer, ForeignKey("areas.id"), nullable=False),
    Column("name", String(60), nullable=False),
    Column("postcode", String(8), nullable=False),
    Column("path", String(200), nullable=False),  # SVG polyline on the town map
    Index("ix_streets_postcode", "postcode"),
)

premises = Table(
    "premises",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=False),  # UPRN-style id
    Column("street_id", Integer, ForeignKey("streets.id"), nullable=False),
    Column("area_id", Integer, ForeignKey("areas.id"), nullable=False),
    Column("label", String(60), nullable=False),  # "14" or "The Old Forge"
    Column("sort_key", Integer, nullable=False),
    Column("kind", String(10), nullable=False),
    Column("rural", Integer, nullable=False),
    CheckConstraint("kind in ('home', 'business')", name="ck_premises_kind"),
    Index("ix_premises_street", "street_id", "sort_key"),
)

pledges = Table(
    "pledges",
    metadata,
    Column("id", String(12), primary_key=True),  # public reference, e.g. BF-7K3M9Q
    Column("premise_id", BigInteger, ForeignKey("premises.id"), nullable=False),
    Column("active_premise_id", BigInteger, nullable=True, unique=True),
    Column("area_id", Integer, ForeignKey("areas.id"), nullable=False),
    Column("plan_code", String(16), nullable=False),
    Column("monthly_pence", Integer, nullable=False),
    Column("voucher_pence", Integer, nullable=False),
    Column("name", String(80), nullable=False),
    Column("email", String(254), nullable=False),
    Column("pledged_on", Date, nullable=False),
    Column("withdrawn_on", Date, nullable=True),
    Column("withdraw_hash", String(64), nullable=False),
    CheckConstraint("monthly_pence > 0", name="ck_pledges_price"),
    CheckConstraint(
        "(withdrawn_on is null and active_premise_id is not null) or "
        "(withdrawn_on is not null and active_premise_id is null)",
        name="ck_pledges_active",
    ),
)

build_months = Table(
    "build_months",
    metadata,
    Column("month", String(7), primary_key=True),  # YYYY-MM
    Column("capacity", Integer, nullable=False),
    Column("booked", Integer, nullable=False, server_default="0"),
    CheckConstraint("booked between 0 and capacity", name="ck_build_months_booked"),
)

idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("request_hash", String(64), nullable=False),
    Column("status_code", Integer, nullable=False),
    Column("response", Text, nullable=False),
    Column("created_on", Date, nullable=False),
)

area_events = Table(
    "area_events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("area_id", Integer, ForeignKey("areas.id"), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("on_date", Date, nullable=False),
    Column("detail", String(200), nullable=False),
    UniqueConstraint("area_id", "kind", name="uq_area_events_once"),
)

ix_pledges_area_day = Index("ix_pledges_area_day", pledges.c.area_id, pledges.c.pledged_on)


def _v1(conn: Connection) -> None:
    metadata.create_all(conn, tables=[areas, streets, premises, pledges, build_months])


def _v2(conn: Connection) -> None:
    metadata.create_all(conn, tables=[idempotency_keys, area_events])


def _v3(conn: Connection) -> None:
    # The timeline and league queries group active pledges by area and day.
    ix_pledges_area_day.create(conn, checkfirst=True)


MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (1, "core tables", _v1),
    (2, "idempotency keys and area events", _v2),
    (3, "pledges by area and day index", _v3),
]


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _record):  # pragma: no cover - driver hook
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        return engine
    return create_engine(
        url, pool_pre_ping=True, pool_recycle=1800, isolation_level="READ COMMITTED"
    )


def migrate(engine: Engine) -> list[int]:
    """Applies pending migrations in order. Returns the versions applied."""
    applied: list[int] = []
    with engine.begin() as conn:
        schema_migrations.create(conn, checkfirst=True)
        done = set(conn.execute(select(schema_migrations.c.version)).scalars())
    for version, name, step in MIGRATIONS:
        if version in done:
            continue
        with engine.begin() as conn:
            step(conn)
            conn.execute(schema_migrations.insert().values(version=version, name=name))
        applied.append(version)
    return applied


def drop_all(engine: Engine) -> None:
    with engine.begin() as conn:
        metadata.drop_all(conn)

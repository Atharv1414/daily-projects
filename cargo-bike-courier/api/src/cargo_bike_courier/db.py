"""Schema, ordered migrations and engine creation. Runs on MySQL 8.4 and on SQLite.

Constraints live in the database, not only in Python: a slot can never be overbooked
(CHECK booked <= capacity), a job past "booked" always has a rider, and an idempotency
key can be used once. The application relies on these when two requests race.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
)
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import StaticPool

metadata = MetaData()

JOB_STATUSES = ("booked", "claimed", "picked_up", "delivered", "cancelled")
BIKES = ("two_wheel", "trike")

schema_migrations = Table(
    "schema_migrations",
    metadata,
    Column("version", Integer, primary_key=True, autoincrement=False),
    Column("name", String(80), nullable=False),
)

riders = Table(
    "riders",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(60), nullable=False),
    Column("bike", String(12), nullable=False),
    Column("pin_salt", String(32), nullable=False),
    Column("pin_hash", String(64), nullable=False),
    Column("max_active", Integer, nullable=False, server_default="3"),
    Column("active", Integer, nullable=False, server_default="1"),
    CheckConstraint("bike in ('two_wheel', 'trike')", name="ck_riders_bike"),
    CheckConstraint("max_active between 1 and 6", name="ck_riders_max_active"),
)

slots = Table(
    "slots",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("day", Date, nullable=False),
    Column("start_hour", Integer, nullable=False),
    Column("bike", String(12), nullable=False),
    Column("starts_at", DateTime, nullable=False),
    Column("ends_at", DateTime, nullable=False),
    Column("capacity", Integer, nullable=False),
    Column("booked", Integer, nullable=False, server_default="0"),
    UniqueConstraint("day", "start_hour", "bike", name="uq_slot"),
    CheckConstraint("booked >= 0", name="ck_slots_booked_nonneg"),
    CheckConstraint("booked <= capacity", name="ck_slots_not_overbooked"),
    CheckConstraint("start_hour between 8 and 16", name="ck_slots_hours"),
    CheckConstraint("bike in ('two_wheel', 'trike')", name="ck_slots_bike"),
)

jobs = Table(
    "jobs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("code", String(12), nullable=False),
    Column("slot_id", Integer, ForeignKey("slots.id"), nullable=False),
    Column("pickup", String(20), nullable=False),
    Column("dropoff", String(20), nullable=False),
    Column("size", String(10), nullable=False),
    Column("kg", Integer, nullable=False),
    Column("speed", String(10), nullable=False),
    Column("bike", String(12), nullable=False),
    Column("distance_m", Integer, nullable=False),
    Column("climb_m", Integer, nullable=False),
    Column("subtotal_pence", Integer, nullable=False),
    Column("vat_pence", Integer, nullable=False),
    Column("total_pence", Integer, nullable=False),
    Column("rider_pay_pence", Integer, nullable=False),
    Column("co2e_g", Integer, nullable=False),
    Column("sender_name", String(80), nullable=False),
    Column("recipient_name", String(80), nullable=False),
    Column("notes", String(240), nullable=False, server_default=""),
    Column("status", String(10), nullable=False, server_default="booked"),
    Column("rider_id", Integer, ForeignKey("riders.id"), nullable=True),
    Column("idempotency_key", String(64), nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("version", Integer, nullable=False, server_default="1"),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
    Column("delivered_at", DateTime, nullable=True),
    UniqueConstraint("code", name="uq_jobs_code"),
    UniqueConstraint("idempotency_key", name="uq_jobs_idempotency"),
    CheckConstraint(
        "status in ('booked', 'claimed', 'picked_up', 'delivered', 'cancelled')",
        name="ck_jobs_status",
    ),
    CheckConstraint(
        "status in ('booked', 'cancelled') or rider_id is not null", name="ck_jobs_rider_set"
    ),
    CheckConstraint("kg between 1 and 120", name="ck_jobs_kg"),
    CheckConstraint("total_pence = subtotal_pence + vat_pence", name="ck_jobs_total"),
    CheckConstraint("pickup <> dropoff", name="ck_jobs_distinct_places"),
)

job_events = Table(
    "job_events",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("job_id", Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
    Column("status", String(10), nullable=False),
    Column("rider_id", Integer, ForeignKey("riders.id"), nullable=True),
    Column("at", DateTime, nullable=False),
    Column("note", String(120), nullable=False, server_default=""),
    Index("ix_job_events_job", "job_id", "id"),
)

# Each migration runs once, in order, and is recorded in schema_migrations. Version 2 came
# after launch: the riders' board ("open jobs, earliest slot first") was scanning every job,
# and the co-op stats page needed delivered jobs by time. EXPLAIN checks are in the tests.
MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (
        1,
        "core tables",
        lambda c: metadata.create_all(c, tables=[riders, slots, jobs, job_events], checkfirst=True),
    ),
    (
        2,
        "board and stats indexes",
        lambda c: (
            c.execute(text("CREATE INDEX ix_jobs_status_slot ON jobs (status, slot_id)")),
            c.execute(text("CREATE INDEX ix_jobs_rider_status ON jobs (rider_id, status)")),
            c.execute(text("CREATE INDEX ix_jobs_delivered ON jobs (delivered_at)")),
        ),
    ),
]


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite") and ":memory:" in url:
        engine = create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    elif url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})
    else:
        engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=10)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record) -> None:  # pragma: no cover - trivial
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.close()

    return engine


def migrate(engine: Engine) -> list[int]:
    """Applies pending migrations. Returns the versions applied (empty when up to date)."""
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

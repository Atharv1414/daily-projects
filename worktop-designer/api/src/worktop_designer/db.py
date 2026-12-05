"""Schema, ordered migrations and engine creation. Runs on MySQL 8.4 and SQLite.

Migrations are plain DDL statements applied in order and recorded in schema_migrations,
so a database can be upgraded in place and re-running is a no-op.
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
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
    text,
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

quotes = Table(
    "quotes",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ref", String(12), nullable=False),
    Column("customer_name", String(120), nullable=False),
    Column("customer_email", String(254), nullable=False),
    Column("status", String(12), nullable=False, server_default="draft"),
    Column("current_revision", Integer, nullable=False, server_default="1"),
    Column("created_at", DateTime, nullable=False),
    Column("updated_at", DateTime, nullable=False),
    UniqueConstraint("ref", name="uq_quotes_ref"),
    CheckConstraint("status in ('draft', 'booked')", name="ck_quotes_status"),
)

quote_revisions = Table(
    "quote_revisions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("quote_id", Integer, ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("design_json", Text, nullable=False),
    Column("total_pence", Integer, nullable=False),
    Column("hours_tenths", Integer, nullable=False),
    Column("note", String(200), nullable=False, server_default=""),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("quote_id", "revision", name="uq_revision_per_quote"),
)

workshop_weeks = Table(
    "workshop_weeks",
    metadata,
    Column("week_start", Date, primary_key=True),
    Column("capacity_tenths", Integer, nullable=False),
    Column("booked_tenths", Integer, nullable=False, server_default="0"),
    CheckConstraint("booked_tenths >= 0", name="ck_weeks_booked_nonneg"),
    CheckConstraint("booked_tenths <= capacity_tenths", name="ck_weeks_not_overbooked"),
)

bookings = Table(
    "bookings",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("quote_id", Integer, ForeignKey("quotes.id"), nullable=False),
    Column("week_start", Date, ForeignKey("workshop_weeks.week_start"), nullable=False),
    Column("hours_tenths", Integer, nullable=False),
    Column("idempotency_key", String(64), nullable=False),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("quote_id", name="uq_one_booking_per_quote"),
    UniqueConstraint("idempotency_key", name="uq_booking_idempotency"),
    Index("ix_bookings_week", "week_start"),
)

# Each migration is applied once, in order. Version 2 arrived after launch, when the
# workshop's "quotes waiting" list (status + most recent first) became slow.
MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (
        1,
        "core tables",
        lambda c: metadata.create_all(
            c, tables=[quotes, quote_revisions, workshop_weeks, bookings], checkfirst=True
        ),
    ),
    (
        2,
        "index quotes by status and recency",
        lambda c: c.execute(
            text("CREATE INDEX ix_quotes_status_updated ON quotes (status, updated_at)")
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
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - driver hook
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


def migrate(engine: Engine) -> list[int]:
    """Apply pending migrations; returns the versions applied this time."""
    applied: list[int] = []
    with engine.begin() as conn:
        schema_migrations.create(conn, checkfirst=True)
        done = set(conn.scalars(select(schema_migrations.c.version)))
        for version, name, step in MIGRATIONS:
            if version in done:
                continue
            step(conn)
            conn.execute(schema_migrations.insert().values(version=version, name=name))
            applied.append(version)
    return applied


def drop_all(engine: Engine) -> None:
    with engine.begin() as conn:
        metadata.drop_all(conn)

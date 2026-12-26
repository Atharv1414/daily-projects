"""Tables, ordered migrations and engine creation, for MySQL 8.4 and SQLite."""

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

schema_migrations = Table(
    "schema_migrations",
    metadata,
    Column("version", Integer, primary_key=True, autoincrement=False),
    Column("name", String(80), nullable=False),
)

visits = Table(
    "visits",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ref", String(12), nullable=False),
    Column("service", String(20), nullable=False),
    Column("day", Date, nullable=False),
    Column("start_quarter", Integer, nullable=False),
    Column("quarters", Integer, nullable=False),
    Column("staff_id", Integer, nullable=False),
    Column("room_id", Integer, nullable=False),
    Column("status", String(10), nullable=False),
    Column("hold_expires_at", DateTime),  # UTC
    Column("follows_id", Integer, ForeignKey("visits.id")),
    Column("idempotency_key", String(64)),
    Column("name", String(120)),
    Column("email", String(254)),
    Column("phone", String(30)),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("ref", name="uq_visits_ref"),
    UniqueConstraint("idempotency_key", name="uq_visits_idempotency"),
    CheckConstraint("status in ('held', 'booked', 'cancelled')", name="ck_visits_status"),
    CheckConstraint("quarters > 0", name="ck_visits_length"),
    # A booked visit has someone's name on it; a cancelled one has nobody's.
    CheckConstraint("status <> 'booked' or name is not null", name="ck_visits_booked_named"),
    CheckConstraint(
        "status <> 'cancelled' or (name is null and email is null and phone is null)",
        name="ck_visits_cancelled_forgotten",
    ),
)

# One row for each quarter of an hour of each clinician and room in use. The primary key is the rule
# that nobody is in two places at once.
claims = Table(
    "claims",
    metadata,
    Column("resource", String(8), primary_key=True),
    Column("day", Date, primary_key=True),
    Column("quarter", Integer, primary_key=True, autoincrement=False),
    Column("visit_id", Integer, ForeignKey("visits.id", ondelete="CASCADE"), nullable=False),
    CheckConstraint("quarter between 0 and 95", name="ck_claims_quarter"),
    Index("ix_claims_day", "day"),
)

MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (
        1,
        "visits and claims",
        lambda c: metadata.create_all(c, tables=[visits, claims], checkfirst=True),
    ),
    (
        2,
        "find expired holds without reading every visit",
        lambda c: c.execute(
            text("CREATE INDEX ix_visits_expiring ON visits (status, hold_expires_at)")
        ),
    ),
]


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        memory = {"poolclass": StaticPool} if ":memory:" in url else {}
        engine = create_engine(url, connect_args={"check_same_thread": False}, **memory)

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_connection, _record) -> None:
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

        return engine
    return create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)


def migrate(engine: Engine) -> list[int]:
    """Applies what is missing, in order. Returns the versions applied this time."""
    applied: list[int] = []
    with engine.begin() as conn:
        schema_migrations.create(conn, checkfirst=True)
        done = set(conn.scalars(select(schema_migrations.c.version)))
        for version, name, step in MIGRATIONS:
            if version not in done:
                step(conn)
                conn.execute(schema_migrations.insert().values(version=version, name=name))
                applied.append(version)
    return applied


def drop_all(engine: Engine) -> None:
    with engine.begin() as conn:
        metadata.drop_all(conn)

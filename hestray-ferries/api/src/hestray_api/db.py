"""Tables, ordered migrations and the engine. Runs on MySQL 8.4, and on SQLite for quick tests.

What must hold even if the Python is wrong is a constraint here: nobody gets off before they get
on, a confirmed vehicle has a lane, and a waiting or cancelled one doesn't.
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

sailings = Table(
    "sailings",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("code", String(12), nullable=False, unique=True),
    Column("sail_date", Date, nullable=False),
    Column("departs", String(5), nullable=False),
    Column("direction", String(4), nullable=False),
    CheckConstraint("direction in ('out', 'back')", name="ck_sailings_direction"),
)
ix_sailings_day = Index("ix_sailings_day", sailings.c.sail_date, sailings.c.departs)

bookings = Table(
    "bookings",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("reference", String(6), nullable=False, unique=True),
    Column("code_hash", String(64), nullable=False),
    Column("sailing_id", Integer, ForeignKey("sailings.id"), nullable=False),
    Column("status", String(9), nullable=False),
    Column("board", Integer, nullable=False),
    Column("alight", Integer, nullable=False),
    Column("passengers", Integer, nullable=False),
    Column("vehicle", String(12)),
    Column("length_cm", Integer),
    Column("height_cm", Integer),
    Column("lane", Integer),
    Column("name", String(80), nullable=False),
    Column("email", String(254), nullable=False),
    Column("fare_pence", Integer, nullable=False),
    Column("created_at", DateTime, nullable=False),
    CheckConstraint("status in ('confirmed', 'standby', 'cancelled')", name="ck_bookings_status"),
    CheckConstraint("board >= 0 and board < alight and alight <= 2", name="ck_bookings_legs"),
    CheckConstraint("passengers between 1 and 9", name="ck_bookings_passengers"),
    CheckConstraint(
        "(vehicle is null and length_cm is null and height_cm is null) or "
        # Spelled out, because "null > 0" is unknown, and a CHECK lets unknown through.
        "(vehicle is not null and length_cm is not null and height_cm is not null"
        " and length_cm > 0 and height_cm > 0)",
        name="ck_bookings_vehicle",
    ),
    CheckConstraint(
        "(lane is not null) = (status = 'confirmed' and vehicle is not null)",
        name="ck_bookings_lane",
    ),
)
ix_bookings_sailing = Index(
    "ix_bookings_sailing", bookings.c.sailing_id, bookings.c.status, bookings.c.id
)

idempotency_keys = Table(
    "idempotency_keys",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("request_hash", String(64), nullable=False),
    Column("response", Text, nullable=False),
    Column("created_at", DateTime, nullable=False),
)


def _v1(conn: Connection) -> None:
    for table in (sailings, bookings):
        metadata.create_all(conn, tables=[table])


def _v2(conn: Connection) -> None:
    metadata.create_all(conn, tables=[idempotency_keys])


MIGRATIONS: list[tuple[int, str, Callable[[Connection], None]]] = [
    (1, "sailings and bookings", _v1),
    (2, "idempotency keys", _v2),
]


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url == "sqlite://" or ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

        return engine
    # READ COMMITTED: after waiting for a sailing's lock we must see what the last holder wrote.
    return create_engine(
        url, pool_pre_ping=True, pool_recycle=1800, isolation_level="READ COMMITTED"
    )


def migrate(engine: Engine) -> list[int]:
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

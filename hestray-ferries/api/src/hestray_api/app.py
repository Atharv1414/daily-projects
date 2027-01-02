"""The HTTP API."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.engine import Engine, RowMapping

from . import bookings as service
from . import ship, stats, timetable
from .config import Settings
from .db import make_engine, migrate, sailings
from .errors import AppError, Invalid

log = logging.getLogger("hestray.http")
LOG_FIELDS = ("request_id", "path", "status", "ms", "reference", "moved", "promoted")
SAMPLES = ("car", "camper", "lorry")  # the three answers shown beside every sailing


class VehicleIn(BaseModel):
    type: str = Field(max_length=12)
    length_cm: int = Field(ge=1, le=5000)
    height_cm: int = Field(ge=1, le=1000)


class TripIn(BaseModel):
    origin: str = Field(max_length=3)
    destination: str = Field(max_length=3)
    passengers: int = Field(ge=1, le=99)
    vehicle: VehicleIn | None = None

    def trip(self) -> service.Trip:
        vehicle = service.Vehicle(**self.vehicle.model_dump()) if self.vehicle else None
        return service.Trip(self.origin, self.destination, self.passengers, vehicle)


class BookingIn(TripIn):
    sailing: str = Field(max_length=12)
    name: str = Field(max_length=80)
    email: str = Field(max_length=254)
    standby: bool = False


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {"level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        data |= {k: getattr(record, k) for k in LOG_FIELDS if hasattr(record, k)}
        return json.dumps(data)


def configure_logging(level: str) -> None:
    root = logging.getLogger("hestray")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    root.setLevel(level)


def _fits(
    rows: list[RowMapping], code: str, origin: str, destination: str, legs: tuple[int, int]
) -> bool:
    """Would a typical vehicle of this kind fit?"""
    kind = ship.VEHICLES[code]
    vehicle = service.Vehicle(code, kind.length, kind.height)
    return service.try_trip(rows, service.Trip(origin, destination, 1, vehicle), legs).fits


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    if engine is None:
        engine = make_engine(settings.database_url)
        migrate(engine)
        service.open_days(engine, settings.clock().date(), timetable.DAYS_OPEN)
    app = FastAPI(
        title="Hestray Ferries",
        version="1.0.0",
        description="Bookings that only succeed if the vehicle fits. The company is invented.",
    )

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        log.info(
            "request",
            extra={
                "request_id": request_id,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
        return response

    @app.exception_handler(AppError)
    async def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse({"error": exc.code, "message": exc.message}, exc.status)

    def today() -> date:
        return settings.clock().date()

    def check_day(day: date) -> None:
        if not today() <= day < today() + timedelta(days=timetable.DAYS_OPEN):
            raise Invalid(f"We take bookings up to {timetable.DAYS_OPEN} days ahead.")

    def times(row: Any, legs: tuple[int, int]) -> dict[str, str]:
        where = (row["sail_date"], row["departs"], row["direction"])
        return {
            "leaves": timetable.call_time(*where, legs[0], False).isoformat(timespec="minutes"),
            "arrives": timetable.call_time(*where, legs[1], True).isoformat(timespec="minutes"),
        }

    @app.get("/api/health")
    def health() -> dict[str, str]:
        with engine.connect() as conn:
            conn.execute(select(1))
        return {"status": "ok"}

    @app.get("/api/ship")
    def describe_ship() -> dict[str, Any]:
        return {
            "today": today().isoformat(),
            "days_open": timetable.DAYS_OPEN,
            "gap_cm": ship.GAP,
            "most_passengers": ship.MOST_PASSENGERS,
            "ports": [vars(p) for p in ship.PORTS],
            "lanes": [vars(lane) for lane in ship.LANES],
            "vehicles": [vars(v) for v in ship.VEHICLES.values()],
        }

    @app.get("/api/busy")
    def busy(first: date | None = None, days: Annotated[int, Query(ge=1, le=60)] = 14):
        start = first or today()
        with engine.connect() as conn:
            return {"days": stats.busy_days(conn, start, start + timedelta(days=days - 1))}

    @app.get("/api/sailings")
    def list_sailings(
        day: date,
        origin: Annotated[str, Query(max_length=3)] = "KIL",
        destination: Annotated[str, Query(max_length=3)] = "HES",
    ) -> dict[str, Any]:
        check_day(day)
        codes = {p.code for p in ship.PORTS}
        if origin not in codes or destination not in codes or origin == destination:
            raise Invalid("Choose two different ports.")
        out = []
        with engine.connect() as conn:
            query = select(sailings).where(sailings.c.sail_date == day)
            for row in conn.execute(query.order_by(sailings.c.departs)).mappings().all():
                legs = ship.stops(row["direction"], origin, destination)
                if legs is None:
                    continue
                rows = service.confirmed(conn, row["id"])
                room = {c: _fits(rows, c, origin, destination, legs) for c in SAMPLES}
                out.append(
                    {
                        "code": row["code"],
                        **times(row, legs),
                        "calls_at": list(ship.route(row["direction"])[legs[0] : legs[1] + 1]),
                        "open": service.is_open(row, legs[0], settings),
                        "seats_left": ship.MOST_PASSENGERS - service.busiest(rows, *legs),
                        "room_for": room,
                    }
                )
        return {"day": day.isoformat(), "sailings": out}

    tightest_seen: dict[str, Any] = {}

    @app.get("/api/tightest")
    def tightest() -> dict[str, Any]:
        """The next outward sailing with room for a car and none for a lorry, for the front page.

        It asks about dozens of sailings, so the answer is kept for five minutes.
        """
        now = settings.clock()
        if tightest_seen and now - tightest_seen["at"] < timedelta(minutes=5):
            return tightest_seen["answer"]
        first_open = None
        found = None
        with engine.connect() as conn:
            query = (
                select(sailings)
                .where(sailings.c.direction == "out")
                .where(sailings.c.sail_date.between(now.date(), now.date() + timedelta(days=13)))
                .order_by(sailings.c.sail_date, sailings.c.departs)
            )
            for row in conn.execute(query).mappings().all():
                if not service.is_open(row, 0, settings):
                    continue
                first_open = first_open or row["code"]
                rows = service.confirmed(conn, row["id"])
                if not _fits(rows, "lorry", "KIL", "HES", (0, 1)) and _fits(
                    rows, "car", "KIL", "HES", (0, 1)
                ):
                    found = row["code"]
                    break
        answer = {"code": found or first_open}
        tightest_seen.update(at=now, answer=answer)
        return answer

    @app.post("/api/sailings/{code}/fit")
    def fit(code: str, body: TripIn) -> dict[str, Any]:
        """Tries a vehicle on the deck without booking it."""
        trip = body.trip()
        with engine.connect() as conn:
            row = service.find_sailing(conn, code)
            legs = service.check_trip(trip, row["direction"])
            rows = service.confirmed(conn, row["id"])
            answer = service.try_trip(rows, trip, legs)
        mine = answer.packing.lanes.get(service.NEW)
        before = {r["reference"]: r["lane"] for r in rows if r["vehicle"]}
        free = [
            sum(lane.length for lane in ship.LANES)
            - sum(i.space for i in answer.items if leg in i.legs)
            for leg in range(2)
        ]
        return {
            "sailing": row["code"],
            "route": list(ship.route(row["direction"])),
            **times(row, legs),
            "board": legs[0],
            "alight": legs[1],
            "open": service.is_open(row, legs[0], settings),
            "fits": answer.fits,
            "reason": answer.reason,
            "lane": mine,
            "others_moved": sum(before[k] != answer.packing.lanes[k] for k in before),
            "free_cm": free,
            "needed_cm": trip.vehicle.length_cm + ship.GAP if trip.vehicle else 0,
            "fare_pence": ship.fare_pence(
                legs[1] - legs[0], trip.passengers, trip.vehicle.length_cm if trip.vehicle else None
            ),
            "deck": service.layout(answer, rows),
        }

    @app.post("/api/bookings", status_code=201)
    def create_booking(
        body: BookingIn,
        idempotency_key: Annotated[str, Header(min_length=8, max_length=64)],
    ) -> dict[str, Any]:
        return service.book(
            engine,
            settings,
            body.sailing,
            body.trip(),
            body.name,
            body.email,
            body.standby,
            idempotency_key,
        )

    # The code travels in the body, not the address, because addresses end up in logs.
    @app.post("/api/bookings/{reference}/view")
    def view_booking(reference: str, body: CodeIn) -> dict[str, Any]:
        return service.view(engine, settings, reference, body.code)

    @app.post("/api/bookings/{reference}/cancel")
    def cancel_booking(reference: str, body: CodeIn) -> dict[str, Any]:
        return service.cancel(engine, settings, reference, body.code)

    return app

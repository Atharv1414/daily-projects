"""Holding, confirming, moving and cancelling visits.

Nothing here checks "is it free?" and then trusts the answer. Free times are read first to choose a
clinician and a room, but it is the insert into `claims` that decides. If someone else got there in
between, the primary key refuses the row, the transaction rolls back and we look again.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TypeVar
from zoneinfo import ZoneInfo

from sqlalchemy import Row, delete, insert, select, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError, OperationalError

from . import clinic, diary
from .config import Settings
from .db import claims, visits
from .errors import HoldExpired, NotFound, NotOffered, SlotTaken

LONDON = ZoneInfo("Europe/London")
_ALPHABET = "ACDEFGHJKMNPQRTVWXY34679"  # nothing that sounds or looks like something else
_ATTEMPTS = 6
_MYSQL_RETRY = {1205, 1213}  # lock wait timeout, deadlock
T = TypeVar("T")


@dataclass(frozen=True)
class Slot:
    day: date
    start: int
    staff_id: int | None = None


@dataclass(frozen=True)
class Person:
    name: str
    email: str
    phone: str


class Desk:
    """The reception desk: every change to the diary goes through here."""

    def __init__(self, engine: Engine, settings: Settings, now: Callable[[], datetime]) -> None:
        self.engine = engine
        self.settings = settings
        self.now = now  # aware, any zone

    # --- reading -------------------------------------------------------------------------------

    def availability(
        self, service_code: str, first: date, days: int, staff_id: int | None = None
    ) -> list[dict]:
        service = _service(service_code)
        with self.engine.connect() as conn:
            taken = self._taken(conn, first, first + timedelta(days=days - 1))
        out = []
        for n in range(days):
            day = first + timedelta(days=n)
            earliest = self._earliest(day)
            choices = (
                []
                if earliest is None
                else diary.options(service, day, taken, staff_id=staff_id, earliest=earliest)
            )
            out.append({"day": day.isoformat(), "times": diary.day_summary(choices)})
        return out

    def get(self, ref: str, code: str) -> dict:
        with self.engine.connect() as conn:
            return self._present(conn, self._find(conn, ref, code))

    # --- changing ------------------------------------------------------------------------------

    def hold(
        self, service_code: str, slot: Slot, key: str, follow_up: Slot | None = None
    ) -> tuple[dict, bool]:
        """Keeps a time for a few minutes while the visitor types. True if this is a repeat."""
        service = _service(service_code)
        if not service.on_its_own:
            raise NotOffered(f"{service.name} is booked together with a fitting.")
        if service.follow_up and follow_up is None:
            raise NotOffered("A fitting is booked together with its follow-up. Choose both times.")
        if not service.follow_up and follow_up is not None:
            raise NotOffered(f"{service.name} has no follow-up visit.")
        if follow_up is not None:
            _check_gap(service, slot.day, follow_up.day)

        def work(conn: Connection) -> tuple[dict, bool]:
            before = conn.execute(select(visits).where(visits.c.idempotency_key == key)).first()
            if before is not None:
                return self._present(conn, before), True
            self._release_expired(conn)
            row = self._place(conn, service, slot, key=key)
            if follow_up is not None:
                # Whoever fits the aids does the review: they know what was changed and why.
                second = Slot(follow_up.day, follow_up.start, row.staff_id)
                self._place(conn, _service(service.follow_up), second, follows=row.id)
            return self._present(conn, row), False

        return self._transaction(work)

    def confirm(self, ref: str, code: str, person: Person) -> dict:
        def work(conn: Connection) -> dict:
            row = self._find(conn, ref, code)
            # One conditional update decides. A visit confirmed twice is simply still booked.
            changed = conn.execute(
                update(visits)
                .where(_with_follow_up(row.id), visits.c.status == "held")
                .where(visits.c.hold_expires_at > self._utc())
                .values(
                    status="booked",
                    hold_expires_at=None,
                    name=person.name,
                    email=person.email,
                    phone=person.phone,
                )
            ).rowcount
            row = self._reload(conn, row.id)
            if changed == 0 and row.status != "booked":
                raise HoldExpired(
                    "We kept that time for you as long as we could. Please choose again."
                )
            return self._present(conn, row)

        return self._transaction(work)

    def move(self, ref: str, code: str, slot: Slot) -> dict:
        """Gives up the old time and takes the new one, or does neither."""

        def work(conn: Connection) -> dict:
            row = self._find(conn, ref, code, lock=True)
            if row.status != "booked":
                raise NotOffered("Only a confirmed visit can be moved.")
            service = _service(row.service)
            self._check_pair(conn, row, slot.day)
            self._release_expired(conn)
            conn.execute(delete(claims).where(claims.c.visit_id == row.id))
            paired = row.follows_id is not None or service.follow_up is not None
            wanted = Slot(slot.day, slot.start, row.staff_id if paired else slot.staff_id)
            option = self._choose(conn, service, wanted)
            conn.execute(
                update(visits)
                .where(visits.c.id == row.id)
                .values(
                    day=slot.day,
                    start_quarter=option.start,
                    staff_id=option.staff_id,
                    room_id=option.room_id,
                )
            )
            self._claim(conn, row.id, service, slot.day, option)
            return self._present(conn, self._reload(conn, row.id))

        return self._transaction(work)

    def cancel(self, ref: str, code: str) -> dict:
        """Frees the time and forgets who it was for. Cancelling twice is harmless."""

        def work(conn: Connection) -> dict:
            row = self._find(conn, ref, code, lock=True)
            ids = select(visits.c.id).where(_with_follow_up(row.id))
            affected = list(conn.scalars(ids))
            conn.execute(delete(claims).where(claims.c.visit_id.in_(affected)))
            conn.execute(
                update(visits)
                .where(visits.c.id.in_(affected))
                .values(status="cancelled", hold_expires_at=None, name=None, email=None, phone=None)
            )
            return self._present(conn, self._reload(conn, row.id))

        return self._transaction(work)

    def release_expired(self) -> int:
        return self._transaction(self._release_expired)

    # --- inside a transaction --------------------------------------------------------------------

    def _transaction(self, work: Callable[[Connection], T]) -> T:
        for _ in range(_ATTEMPTS):
            try:
                with self.engine.begin() as conn:
                    return work(conn)
            except IntegrityError:
                continue  # someone took a quarter we wanted: look at the diary again
            except OperationalError as error:
                if not error.orig or error.orig.args[0] not in _MYSQL_RETRY:
                    raise
        raise SlotTaken("That time has just gone. Please choose another.")

    def _place(
        self,
        conn: Connection,
        service: clinic.Service,
        slot: Slot,
        key: str | None = None,
        follows: int | None = None,
    ) -> Row:
        option = self._choose(conn, service, slot)
        visit_id = conn.execute(
            insert(visits).values(
                ref=_new_ref(),
                service=service.code,
                day=slot.day,
                start_quarter=option.start,
                quarters=service.quarters,
                staff_id=option.staff_id,
                room_id=option.room_id,
                status="held",
                hold_expires_at=self._utc() + timedelta(minutes=self.settings.hold_minutes),
                follows_id=follows,
                idempotency_key=key,
                created_at=self._utc(),
            )
        ).inserted_primary_key[0]
        self._claim(conn, visit_id, service, slot.day, option)
        return self._reload(conn, visit_id)

    def _choose(self, conn: Connection, service: clinic.Service, slot: Slot) -> diary.Option:
        earliest = self._earliest(slot.day)
        if earliest is None or slot.start < earliest:
            raise NotOffered("That time is too soon, or further ahead than the diary goes.")
        wide_open = diary.options(service, slot.day, [], staff_id=slot.staff_id)
        if all(o.start != slot.start for o in wide_open):
            raise NotOffered("The clinic does not offer that visit at that time.")
        taken = self._taken(conn, slot.day, slot.day)
        for option in diary.options(service, slot.day, taken, staff_id=slot.staff_id):
            if option.start == slot.start:
                return option
        raise SlotTaken("That time has just gone. Please choose another.")

    def _claim(
        self,
        conn: Connection,
        visit_id: int,
        service: clinic.Service,
        day: date,
        option: diary.Option,
    ) -> None:
        wanted = diary.claims_for(
            day, option.start, service.quarters, option.staff_id, option.room_id
        )
        conn.execute(
            insert(claims),
            [
                {"resource": c.resource, "day": c.day, "quarter": c.quarter, "visit_id": visit_id}
                for c in wanted
            ],
        )

    def _release_expired(self, conn: Connection) -> int:
        stale = list(
            conn.scalars(
                select(visits.c.id).where(
                    visits.c.status == "held", visits.c.hold_expires_at <= self._utc()
                )
            )
        )
        if not stale:
            return 0
        # Marking first makes this safe beside a confirm: the second update matches nothing.
        ended = conn.execute(
            update(visits)
            .where(visits.c.id.in_(stale), visits.c.status == "held")
            .values(status="cancelled", hold_expires_at=None)
        ).rowcount
        gone = select(visits.c.id).where(visits.c.id.in_(stale), visits.c.status == "cancelled")
        conn.execute(delete(claims).where(claims.c.visit_id.in_(list(conn.scalars(gone)))))
        return ended

    def _taken(self, conn: Connection, first: date, last: date) -> list[diary.Claim]:
        """Claims in force. An expired hold no longer counts, even before it is cleared away."""
        rows = conn.execute(
            select(claims.c.resource, claims.c.day, claims.c.quarter)
            .join(visits, visits.c.id == claims.c.visit_id)
            .where(claims.c.day.between(first, last))
            .where((visits.c.status == "booked") | (visits.c.hold_expires_at > self._utc()))
        )
        return [diary.Claim(*row) for row in rows]

    def _find(self, conn: Connection, ref: str, code: str, lock: bool = False) -> Row:
        query = select(visits).where(visits.c.ref == ref.upper())
        row = conn.execute(query.with_for_update() if lock else query).first()
        # The same answer whether the reference or the code is wrong, so neither can be guessed at.
        if not hmac.compare_digest(self.code(ref.upper()), code.upper()) or row is None:
            raise NotFound("We can't find a visit with that reference and code.")
        return row

    def _reload(self, conn: Connection, visit_id: int) -> Row:
        return conn.execute(select(visits).where(visits.c.id == visit_id)).one()

    def _check_pair(self, conn: Connection, row: Row, new_day: date) -> None:
        if row.follows_id is not None:
            first = self._reload(conn, row.follows_id)
            _check_gap(_service(first.service), first.day, new_day)
        elif _service(row.service).follow_up:
            second = conn.execute(select(visits).where(visits.c.follows_id == row.id)).one()
            _check_gap(_service(row.service), new_day, second.day)

    # --- odds and ends ----------------------------------------------------------------------------

    def code(self, ref: str) -> str:
        """The visit's private code. Worked out from the reference, so it is never stored."""
        digest = hmac.new(self.settings.code_secret.encode(), ref.encode(), hashlib.sha256).digest()
        return base64.b32encode(digest[:5]).decode()

    def _utc(self) -> datetime:
        return self.now().astimezone(UTC).replace(tzinfo=None, microsecond=0)

    def _earliest(self, day: date) -> int | None:
        """The first quarter that can still be booked on a day, or None if none can."""
        soonest = self.now().astimezone(LONDON) + timedelta(minutes=self.settings.notice_minutes)
        if day < soonest.date() or day > soonest.date() + timedelta(
            days=self.settings.horizon_days
        ):
            return None
        if day > soonest.date():
            return 0
        minutes = soonest.hour * 60 + soonest.minute
        return -(-minutes // clinic.QUARTER_MINUTES)

    def _present(self, conn: Connection, row: Row) -> dict:
        out = {
            "ref": row.ref,
            "code": self.code(row.ref),
            "service": row.service,
            "day": row.day.isoformat(),
            "start": row.start_quarter,
            "quarters": row.quarters,
            "staff_id": row.staff_id,
            "room": clinic.ROOMS_BY_ID[row.room_id].name,
            "status": row.status,
            "hold_expires_at": f"{row.hold_expires_at.isoformat()}Z"
            if row.hold_expires_at
            else None,
            "name": row.name,
        }
        second = conn.execute(select(visits).where(visits.c.follows_id == row.id)).first()
        out["follow_up"] = self._present(conn, second) if second is not None else None
        return out


def _service(code: str) -> clinic.Service:
    try:
        return clinic.SERVICES[code]
    except KeyError:
        raise NotOffered(f"The clinic has no service called {code!r}.") from None


def _check_gap(service: clinic.Service, first: date, second: date) -> None:
    low, high = service.follow_up_days
    if not low <= (second - first).days <= high:
        raise NotOffered(f"The follow-up has to be {low} to {high} days after the fitting.")


def _with_follow_up(visit_id: int):
    return (visits.c.id == visit_id) | (visits.c.follows_id == visit_id)


def _new_ref() -> str:
    return "WH" + "".join(secrets.choice(_ALPHABET) for _ in range(6))

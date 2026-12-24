"""Benches: finding one, taking it, giving it back, and working through the day.

A visitor needs a skill, not a person. Several repairers can mend a lamp, but only one of today's
team may be able to restring a radio as well. If lamps go to whoever is first on the list, the
radio person is busy when the radio arrives. So a booking takes the bench whose repairer can do
the *fewest* other things.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta

from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .catalogue import BY_ID
from .config import LONDON, Clock
from .errors import NotAllowedNow, NotFound, SlotTaken, Unauthorised
from .ledger import words
from .models import BookingIn, OutcomeIn

log = logging.getLogger(__name__)

# No 0/O, 1/I/L: tickets are read off a phone and typed back.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
BIRDS = ("WREN", "RUFF", "TEAL", "KNOT", "SWAN", "ROOK", "CROW", "LARK", "SMEW", "DOVE")
LEAST_FLEXIBLE_FIRST = [("flex", ASCENDING), ("start", ASCENDING), ("_id", ASCENDING)]


def digest(token: str) -> str:
    return hashlib.sha256(token.strip().upper().encode()).hexdigest()


def starts_at(session: str, start: str) -> datetime:
    return datetime.fromisoformat(f"{session}T{start}").replace(tzinfo=LONDON)


class Benches:
    def __init__(self, db: Database, clock: Clock, bench_token: str | None) -> None:
        self.db = db
        self.clock = clock
        self._bench_hash = digest(bench_token) if bench_token else None

    # Visitors

    def sessions(self) -> list[dict]:
        """Coming sessions, with the places left for each skill."""
        today = self.clock.today().isoformat()
        rows = self.db.slots.aggregate(
            [
                {"$match": {"session": {"$gte": today}}},
                {"$unwind": "$skills"},
                {
                    "$group": {
                        "_id": {"session": "$session", "skill": "$skills"},
                        "free": {"$sum": {"$cond": [{"$eq": ["$status", "open"]}, 1, 0]}},
                    }
                },
            ]
        )
        found: dict[str, dict[str, int]] = {}
        for row in rows:
            found.setdefault(row["_id"]["session"], {})[row["_id"]["skill"]] = row["free"]
        return [
            {"date": date, "opens": "10:00", "closes": "13:00", "free": dict(sorted(free.items()))}
            for date, free in sorted(found.items())
        ]

    def times(self, session: str, skill: str) -> list[dict]:
        """Every half hour of a session, and how many benches could take this skill then."""
        if self.db.slots.count_documents({"session": session}, limit=1) == 0:
            raise NotFound("There's no session on that day.")
        free: dict[str, int] = {}
        for slot in self.db.slots.find(
            {"session": session}, {"start": 1, "skills": 1, "status": 1}
        ):
            fits = (
                slot["status"] == "open"
                and skill in slot["skills"]
                and starts_at(session, slot["start"]) > self.clock.now()
            )
            free[slot["start"]] = free.get(slot["start"], 0) + int(fits)
        return [{"start": start, "free": n} for start, n in sorted(free.items())]

    def book(self, request: BookingIn, key: str) -> tuple[dict, bool]:
        """Takes a bench. Returns the ticket, and whether this is a repeat of an earlier request.

        The token is derived from the idempotency key, so a phone that retries after losing the
        first reply still gets its ticket. Only hashes of the token and the key are stored, so the
        database can't be used to collect somebody else's ticket.
        """
        key_hash = hashlib.sha256(key.encode()).hexdigest()
        repeat = self.db.slots.find_one({"booking.key": key_hash})
        if repeat:
            return self._repeat(repeat, request, key), True

        item = BY_ID[request.item]
        now = self.clock.now()
        query: dict = {"session": request.session, "skills": item.skill, "status": "open"}
        if request.start:
            if starts_at(request.session, request.start) <= now:
                raise NotAllowedNow("That time has already started. Pick a later one.")
            query["start"] = request.start
        elif request.session == self.clock.today().isoformat():
            query["start"] = {"$gt": now.astimezone(LONDON).strftime("%H:%M")}
        elif request.session < self.clock.today().isoformat():
            raise NotAllowedNow("That session is over.")

        token = self._token_for(key)
        booking = {
            "token_hash": digest(token),
            "key": key_hash,
            "item": request.item,
            "part": request.part,
            "name": request.name,
            "note": request.note,
            "at": now.isoformat(timespec="seconds"),
        }
        for _ in range(5):
            booking["ref"] = f"PC-{secrets.randbelow(9000) + 1000}"
            try:
                slot = self.db.slots.find_one_and_update(
                    query,
                    {"$set": {"status": "booked", "booking": booking}},
                    sort=LEAST_FLEXIBLE_FIRST,
                    return_document=ReturnDocument.AFTER,
                )
            except DuplicateKeyError:
                # Either the same request landed twice at once, or the ref is in use.
                repeat = self.db.slots.find_one({"booking.key": key_hash})
                if repeat:
                    return self._repeat(repeat, request, key), True
                continue
            if slot is None:
                raise self._full(request, item.skill)
            log.info("booked", extra={"fields": {"slot": slot["_id"], "item": request.item}})
            return {**self._ticket(slot), "token": token}, False
        raise SlotTaken("We couldn't make a ticket just now. Please try again.")

    def ticket(self, ref: str, token: str) -> dict:
        return self._ticket(self._mine(ref, token))

    def cancel(self, ref: str, token: str) -> None:
        slot = self._mine(ref, token)
        freed = self.db.slots.update_one(
            {"_id": slot["_id"], "status": "booked", "booking.ref": slot["booking"]["ref"]},
            {"$set": {"status": "open", "booking": None}},
        )
        if freed.modified_count == 0:
            raise NotAllowedNow("It's already on the bench, so it can't be cancelled.")
        log.info("cancelled", extra={"fields": {"slot": slot["_id"]}})

    # Volunteers

    def check_volunteer(self, header: str | None) -> None:
        sent = header[7:] if header and header.lower().startswith("bearer ") else ""
        if not self._bench_hash or not hmac.compare_digest(digest(sent), self._bench_hash):
            raise Unauthorised("That bench code isn't right.")

    def board(self, session: str) -> dict:
        slots = list(self.db.slots.find({"session": session}).sort([("start", 1), ("_id", 1)]))
        if not slots:
            raise NotFound("There's no session on that day.")
        people: dict[str, dict] = {}
        for slot in slots:
            person = people.setdefault(
                slot["repairer"],
                {"repairer": slot["repairer"], "skills": slot["skills"], "slots": []},
            )
            booking = slot["booking"]
            person["slots"].append(
                {
                    "id": slot["_id"],
                    "start": slot["start"],
                    "status": slot["status"],
                    "outcome": slot.get("outcome"),
                    "job": booking
                    and {k: booking[k] for k in ("ref", "item", "part", "name", "note")},
                }
            )
        return {
            "session": session,
            "today": session == self.clock.today().isoformat(),
            "people": sorted(people.values(), key=lambda p: p["repairer"]),
        }

    def start(self, slot_id: str) -> dict:
        self._on_the_day(slot_id)
        slot = self.db.slots.find_one_and_update(
            {"_id": slot_id, "status": "booked"},
            {"$set": {"status": "mending"}},
            return_document=ReturnDocument.AFTER,
        )
        if slot is None:
            raise NotAllowedNow("Only a job that's waiting can be started.")
        return {"id": slot_id, "status": "mending"}

    def finish(self, slot_id: str, result: OutcomeIn) -> dict:
        """Writes the ledger, then closes the bench.

        The ledger entry's id is the slot's id. If we stop between the two writes, the volunteer
        presses the button again and the second insert is refused instead of counted twice.
        """
        self._on_the_day(slot_id)
        slot = self.db.slots.find_one({"_id": slot_id, "status": "mending"})
        if slot is None:
            raise NotAllowedNow("Start the job before you finish it.")
        entry = {
            "_id": slot_id,
            "date": slot["session"],
            "item": slot["booking"]["item"],
            "part": slot["booking"]["part"],
            "outcome": result.outcome,
            "repairer": slot["repairer"],
            "note": result.note,
            "words": words(result.note),
        }
        try:
            self.db.repairs.insert_one(entry)
        except DuplicateKeyError:
            entry = self.db.repairs.find_one({"_id": slot_id})
        self.db.slots.update_one(
            {"_id": slot_id, "status": "mending"},
            {"$set": {"status": "done", "outcome": entry["outcome"]}},
        )
        log.info("finished", extra={"fields": {"slot": slot_id, "outcome": entry["outcome"]}})
        return {"id": slot_id, "status": "done", "outcome": entry["outcome"]}

    # Internals

    def _on_the_day(self, slot_id: str) -> None:
        if slot_id[:10] != self.clock.today().isoformat():
            raise NotAllowedNow("Jobs can only be worked on during their own session.")

    @staticmethod
    def _token_for(key: str) -> str:
        raw = hashlib.sha256(f"ticket:{key}".encode()).digest()
        return BIRDS[raw[0] % len(BIRDS)] + "-" + "".join(ALPHABET[b % 31] for b in raw[1:5])

    def _repeat(self, slot: dict, request: BookingIn, key: str) -> dict:
        booking = slot["booking"]
        if (booking["item"], booking["part"], booking["name"]) != (
            request.item,
            request.part,
            request.name,
        ):
            raise NotAllowedNow("That request key was used for a different booking.")
        return {**self._ticket(slot), "token": self._token_for(key)}

    def _mine(self, ref: str, token: str) -> dict:
        slot = self.db.slots.find_one({"booking.ref": ref.strip().upper()})
        # The same answer whichever half is wrong, so refs can't be fished for.
        stored = slot["booking"]["token_hash"] if slot else digest("nobody")
        if not hmac.compare_digest(digest(token), stored) or slot is None:
            raise Unauthorised("That ticket number and code don't match a booking.")
        return slot

    def _ticket(self, slot: dict) -> dict:
        booking = slot["booking"]
        begin = starts_at(slot["session"], slot["start"])
        return {
            "ref": booking["ref"],
            "session": slot["session"],
            "start": slot["start"],
            "end": (begin + timedelta(minutes=30)).strftime("%H:%M"),
            "repairer": slot["repairer"],
            "item": booking["item"],
            "part": booking["part"],
            "name": booking["name"],
            "note": booking["note"],
            "status": slot["status"],
            "outcome": slot.get("outcome"),
        }

    def _full(self, request: BookingIn, skill: str) -> SlotTaken:
        if self.db.slots.count_documents({"session": request.session}, limit=1) == 0:
            raise NotFound("There's no session on that day.")
        others = [t for t in self.times(request.session, skill) if t["free"] > 0]
        if others:
            return SlotTaken("That time has just gone. These are still free.", others)
        return SlotTaken("Every bench that could take this is booked. Try the next session.")

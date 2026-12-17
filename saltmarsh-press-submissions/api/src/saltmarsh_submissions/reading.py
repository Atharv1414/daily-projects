"""The blind reading queue.

A reader claims the next manuscript and holds a lease on it while they read. Claims are
one `find_one_and_update`, so two readers pressing "next" together get different
manuscripts. Readers see the title, pitch and opening pages: never the author's name,
and never another reader's scores until their own are in.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from pymongo import ASCENDING, ReturnDocument
from pymongo.database import Database

from . import calibration, rubric, workflow
from .config import Clock, Settings
from .errors import AppError, LeaseLost, NotFound
from .models import ReadIn

log = logging.getLogger(__name__)


def _as_utc(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


class ReadingQueue:
    def __init__(self, db: Database, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings

    def _claimable(self, reader_id: str, now: datetime) -> dict:
        return {
            "status": {"$in": list(workflow.READABLE)},
            "read_by": {"$ne": reader_id},
            "$or": [{"lease": None}, {"lease.until": {"$lt": now}}],
        }

    def current(self, reader: dict) -> dict | None:
        now = self.clock.now()
        sub = self.db.submissions.find_one(
            {"lease.reader": reader["_id"], "lease.until": {"$gte": now}}
        )
        return None if sub is None else self._reader_view(sub, reader)

    def claim(self, reader: dict) -> dict | None:
        """The reader's current manuscript if they hold one, else the next in the queue:
        tiebreaks first, then the longest-waiting. None when there's nothing to read."""
        held = self.current(reader)
        if held is not None:
            return held
        now = self.clock.now()
        until = now + timedelta(minutes=self.settings.lease_minutes)
        sub = self.db.submissions.find_one_and_update(
            self._claimable(reader["_id"], now),
            {"$set": {"lease": {"reader": reader["_id"], "until": until}}},
            sort=[("priority", ASCENDING), ("received_at", ASCENDING)],
            return_document=ReturnDocument.AFTER,
        )
        if sub is None:
            return None
        log.info("claimed", extra={"fields": {"ref": sub["_id"], "reader": reader["_id"]}})
        return self._reader_view(sub, reader)

    def release(self, reader: dict, ref: str) -> None:
        self.db.submissions.update_one(
            {"_id": ref, "lease.reader": reader["_id"]}, {"$unset": {"lease": ""}}
        )

    def waiting(self, reader: dict) -> dict:
        now = self.clock.now()
        query = self._claimable(reader["_id"], now)
        return {
            "for_you": self.db.submissions.count_documents(query),
            "tiebreaks": self.db.submissions.count_documents({**query, "status": "tiebreak"}),
            "read_by_you": self.db.submissions.count_documents({"read_by": reader["_id"]}),
        }

    def submit_read(self, reader: dict, ref: str, body: ReadIn) -> dict:
        problems = rubric.validate_scores(body.scores)
        if problems:
            raise AppError("Check the scores.", problems)
        now = self.clock.now()
        read = {
            "reader": reader["_id"],
            "scores": {c: body.scores[c] for c in rubric.CRITERIA},
            "total": rubric.total(body.scores),
            "note": body.note,
            "at": now,
        }
        # Only the lease holder, only while the lease lasts, only once per reader.
        sub = self.db.submissions.find_one_and_update(
            {
                "_id": ref,
                "lease.reader": reader["_id"],
                "lease.until": {"$gte": now},
                "read_by": {"$ne": reader["_id"]},
                "status": {"$in": list(workflow.READABLE)},
            },
            {
                "$push": {"reads": read},
                "$addToSet": {"read_by": reader["_id"]},
                "$unset": {"lease": ""},
            },
            return_document=ReturnDocument.AFTER,
        )
        if sub is None:
            if self.db.submissions.find_one({"_id": ref}) is None:
                raise NotFound("There's no manuscript with that reference.")
            raise LeaseLost(
                "Your hold on this manuscript ran out or it was withdrawn. "
                "Your scores weren't saved; claim the next one."
            )
        return self._settle(sub, reader)

    def _settle(self, sub: dict, reader: dict) -> dict:
        """Moves the manuscript on according to how many reads it has and how far apart
        they are. Conditional on the read count, so a racing read can't be lost."""
        stats = calibration.reader_stats(self.all_reads())
        adjusted = [
            round(calibration.adjusted_total(r["total"], r["reader"], stats)) for r in sub["reads"]
        ]
        outcome = rubric.after_read(
            adjusted,
            disagreement=self.settings.disagreement_points,
            threshold=self.settings.shortlist_threshold,
        )
        workflow.check(sub["status"], outcome.status)
        now = self.clock.now()
        update: dict = {"$set": {"status": outcome.status}}
        if outcome.status != sub["status"]:
            update["$push"] = {"history": {"status": outcome.status, "at": now}}
        if outcome.status == "tiebreak":
            update["$set"]["priority"] = 0
        if outcome.status == "editor":
            update["$set"].update(
                {"consensus": outcome.consensus, "recommended": outcome.recommended, "priority": 1}
            )
        self.db.submissions.update_one(
            {"_id": sub["_id"], "reads": {"$size": len(sub["reads"])}}, update
        )
        if outcome.status != sub["status"]:
            self.db.events.insert_one(
                {"ref": sub["_id"], "at": now, "to": outcome.status, "by": reader["_id"]}
            )
        others = [
            {
                "reader": r["reader"] if r["reader"] == reader["_id"] else "another reader",
                "total": r["total"],
            }
            for r in sub["reads"]
        ]
        return {"ref": sub["_id"], "status": outcome.status, "reads": others}

    def all_reads(self) -> list[calibration.Read]:
        reads: list[calibration.Read] = []
        for sub in self.db.submissions.find({"reads.0": {"$exists": True}}, {"reads": 1}):
            for r in sub["reads"]:
                reads.append(calibration.Read(sub["_id"], r["reader"], r["total"]))
        return reads

    def _reader_view(self, sub: dict, reader: dict) -> dict:
        return {
            "ref": sub["_id"],
            "title": sub["title"],
            "genre": sub["genre"],
            "words": sub["words"],
            "pitch": sub["pitch"],
            "opening": sub["opening"],
            "opening_words": sub.get("opening_words", 0),
            "tiebreak": sub["status"] == "tiebreak",
            "reads_so_far": len(sub["reads"]),
            "lease_until": _as_utc(sub["lease"]["until"]).isoformat(),
            "rubric": [{"key": k, "question": q} for k, q in rubric.CRITERIA.items()],
        }

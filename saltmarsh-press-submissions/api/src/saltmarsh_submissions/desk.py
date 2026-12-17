"""The editor's desk: the calibrated shortlist, decisions, reader calibration and the
public numbers on the home page."""

from __future__ import annotations

from datetime import datetime
from statistics import mean, median

from pymongo import ReturnDocument
from pymongo.database import Database

from . import calibration, workflow
from .config import Clock, Settings
from .errors import AppError, NotFound
from .models import DecisionIn
from .press import window_view
from .reading import ReadingQueue

SORTS = ("calibrated", "raw", "oldest")
DECIDED = ("full_requested", "declined", "accepted")


def _combine(totals: list[float]) -> float:
    if len(totals) >= 3:
        return float(sorted(totals[:3])[1])
    return mean(totals)


class Desk:
    def __init__(self, db: Database, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings
        self.queue = ReadingQueue(db, clock, settings)

    def _names(self) -> dict[str, str]:
        return {r["_id"]: r["name"] for r in self.db.readers.find({}, {"name": 1})}

    def shortlist(
        self,
        *,
        genre: str | None = None,
        sort: str = "calibrated",
        page: int = 1,
        per_page: int = 10,
        recommended_only: bool = False,
    ) -> dict:
        if sort not in SORTS:
            raise AppError(f"Sort by one of: {', '.join(SORTS)}.")
        if page < 1 or not 1 <= per_page <= 50:
            raise AppError("Pages start at 1 and hold 1 to 50 manuscripts.")
        stats = calibration.reader_stats(self.queue.all_reads())
        names = self._names()
        query: dict = {"status": "editor"}
        if genre:
            query["genre"] = genre
        rows = []
        for sub in self.db.submissions.find(query, {"opening": 0}):
            raw = [r["total"] for r in sub["reads"]]
            adjusted = [
                calibration.adjusted_total(r["total"], r["reader"], stats) for r in sub["reads"]
            ]
            calibrated = round(_combine(adjusted), 2)
            if recommended_only and calibrated < self.settings.shortlist_threshold:
                continue
            rows.append(
                {
                    "ref": sub["_id"],
                    "title": sub["title"],
                    "genre": sub["genre"],
                    "words": sub["words"],
                    "pitch": sub["pitch"],
                    "received": sub["received_at"].date().isoformat(),
                    "raw": round(_combine(raw), 2),
                    "calibrated": calibrated,
                    "reads": [
                        {
                            "reader": names.get(r["reader"], r["reader"]),
                            "total": r["total"],
                            "adjusted": round(
                                calibration.adjusted_total(r["total"], r["reader"], stats), 1
                            ),
                            "scores": r["scores"],
                            "note": r["note"],
                        }
                        for r in sub["reads"]
                    ],
                }
            )
        raw_rank = {
            r["ref"]: i + 1 for i, r in enumerate(sorted(rows, key=lambda r: (-r["raw"], r["ref"])))
        }
        for row in rows:
            row["raw_rank"] = raw_rank[row["ref"]]
        if sort == "calibrated":
            rows.sort(key=lambda r: (-r["calibrated"], r["ref"]))
        elif sort == "raw":
            rows.sort(key=lambda r: (-r["raw"], r["ref"]))
        else:
            rows.sort(key=lambda r: (r["received"], r["ref"]))
        for i, row in enumerate(rows):
            row["rank"] = i + 1
        start = (page - 1) * per_page
        genres = sorted(self.db.submissions.distinct("genre", {"status": "editor"}))
        return {
            "total": len(rows),
            "page": page,
            "per_page": per_page,
            "pages": max(1, -(-len(rows) // per_page)),
            "sort": sort,
            "genre": genre,
            "genres": genres,
            "threshold": self.settings.shortlist_threshold,
            "items": rows[start : start + per_page],
        }

    def decide(self, editor: dict, ref: str, body: DecisionIn) -> dict:
        sub = self.db.submissions.find_one({"_id": ref})
        if sub is None:
            raise NotFound("There's no manuscript with that reference.")
        workflow.check(sub["status"], body.decision)
        now = self.clock.now()
        updated = self.db.submissions.find_one_and_update(
            {"_id": ref, "status": sub["status"]},  # unchanged since we looked
            {
                "$set": {"status": body.decision, "decided_by": editor["_id"]},
                "$push": {"history": {"status": body.decision, "at": now, "note": body.note}},
            },
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise AppError("Someone else has just changed this manuscript. Reload and look again.")
        self.db.events.insert_one(
            {"ref": ref, "at": now, "to": body.decision, "by": editor["_id"], "note": body.note}
        )
        return {"ref": ref, "status": body.decision}

    def calibration_report(self) -> dict:
        reads = self.queue.all_reads()
        stats = calibration.reader_stats(reads)
        names = self._names()
        readers = sorted(stats.values(), key=lambda s: s.leniency)
        raw_kappa = calibration.first_pair_kappa(reads)
        cal_kappa = calibration.first_pair_kappa(reads, stats)
        return {
            "readers": [
                {
                    "id": s.reader,
                    "name": names.get(s.reader, s.reader),
                    "reads": s.reads,
                    "shared": s.shared,
                    "mean_total": s.mean_total,
                    "leniency": s.leniency,
                    "raw_leniency": s.raw_leniency,
                    "mean_abs_gap": s.mean_abs_gap,
                    "correlation": s.correlation,
                }
                for s in readers
            ],
            "agreement": {
                "raw_kappa": None if raw_kappa is None else round(raw_kappa, 3),
                "calibrated_kappa": None if cal_kappa is None else round(cal_kappa, 3),
            },
            "history": self._history_effect(stats),
        }

    def _history_effect(self, stats: dict[str, calibration.ReaderStats]) -> dict:
        """On decided manuscripts: how well raw versus calibrated scores pick out the ones the
        editors went on to request in full."""
        decided = list(
            self.db.submissions.find({"status": {"$in": list(DECIDED)}}, {"reads": 1, "status": 1})
        )
        if not decided:
            return {"decided": 0}
        requested = {s["_id"] for s in decided if s["status"] in ("full_requested", "accepted")}
        k = len(requested)

        def top(score) -> set[str]:
            ranked = sorted(decided, key=lambda s: (-score(s), s["_id"]))
            return {s["_id"] for s in ranked[:k]}

        def raw(s):
            return _combine([r["total"] for r in s["reads"]])

        def cal(s):
            return _combine(
                [calibration.adjusted_total(r["total"], r["reader"], stats) for r in s["reads"]]
            )

        raw_top, cal_top = top(raw), top(cal)
        return {
            "decided": len(decided),
            "requested": k,
            "raw_hits": len(raw_top & requested),
            "calibrated_hits": len(cal_top & requested),
            "changed_places": len(cal_top - raw_top),
        }

    def stats(self) -> dict:
        today = self.clock.today()
        windows = [window_view(w, today) for w in self.db.windows.find().sort("opens", -1)]
        current = next((w for w in windows if w["state"] in ("open", "full")), windows[0])
        by_genre = list(
            self.db.submissions.aggregate(
                [
                    {"$match": {"window": current["id"]}},
                    {"$group": {"_id": "$genre", "count": {"$sum": 1}}},
                    {"$sort": {"count": -1, "_id": 1}},
                ]
            )
        )
        answered_days: list[int] = []
        requested = 0
        decided = 0
        for sub in self.db.submissions.find(
            {"status": {"$in": list(DECIDED)}}, {"history": 1, "received_at": 1, "status": 1}
        ):
            decided += 1
            requested += sub["status"] in ("full_requested", "accepted")
            first = next(h for h in sub["history"] if h["status"] in DECIDED)
            answered_days.append((_date(first["at"]) - _date(sub["received_at"])).days)
        return {
            "today": today.isoformat(),
            "window": current,
            "windows": windows,
            "genres": [{"genre": g["_id"], "count": g["count"]} for g in by_genre],
            "answered": decided,
            "median_days_to_answer": median(answered_days) if answered_days else None,
            "within_twelve_weeks": round(
                sum(d <= 84 for d in answered_days) / len(answered_days), 3
            )
            if answered_days
            else None,
            "full_requests": requested,
            "readers": self.db.readers.count_documents({"role": "reader"}),
        }


def _date(value: datetime):
    return value.date()

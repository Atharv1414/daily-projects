"""Submissions: windows that can't overfill, idempotent sending, private status and
withdrawal. The author's identity lives in its own collection; readers never query it."""

from __future__ import annotations

import contextlib
import logging
from datetime import date, datetime
from typing import Any

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from . import workflow
from .auth import digest, new_status_token, same
from .config import Clock, Settings
from .errors import AppError, Conflict, NotFound, Unauthorised, WindowClosed, WindowFull
from .models import SubmissionIn, word_count

log = logging.getLogger(__name__)


def title_key(title: str) -> str:
    return " ".join("".join(ch for ch in title.lower() if ch.isalnum() or ch.isspace()).split())


def window_view(window: dict, today: date) -> dict:
    opens = date.fromisoformat(window["opens"])
    closes = date.fromisoformat(window["closes"])
    if today < opens:
        state = "upcoming"
    elif today > closes:
        state = "closed"
    elif window["room"] <= 0:
        state = "full"
    else:
        state = "open"
    return {
        "id": window["_id"],
        "name": window["name"],
        "opens": window["opens"],
        "closes": window["closes"],
        "cap": window["cap"],
        "received": window["received"],
        "remaining": max(0, window["cap"] - window["received"]),
        "days_left": max(0, (closes - today).days) if state == "open" else 0,
        "genres": window["genres"],
        "state": state,
    }


class Press:
    def __init__(self, db: Database, clock: Clock, settings: Settings) -> None:
        self.db = db
        self.clock = clock
        self.settings = settings

    # windows ---------------------------------------------------------------------------
    def windows(self) -> list[dict]:
        today = self.clock.today()
        return [window_view(w, today) for w in self.db.windows.find().sort("opens", -1)]

    def _reserve_place(self, window_id: str, genre: str) -> int:
        today = self.clock.today().isoformat()
        # One conditional update: the window is open today, takes this genre and has room.
        # Two authors sending the last place at once can't both get it.
        window = self.db.windows.find_one_and_update(
            {
                "_id": window_id,
                "opens": {"$lte": today},
                "closes": {"$gte": today},
                "genres": genre,
                "room": {"$gt": 0},
            },
            {"$inc": {"received": 1, "room": -1}},
            return_document=ReturnDocument.AFTER,
        )
        if window is not None:
            return int(window["received"])
        found = self.db.windows.find_one({"_id": window_id})
        if found is None:
            raise NotFound("There is no submission window with that name.")
        view = window_view(found, self.clock.today())
        if view["state"] == "full":
            raise WindowFull(
                f"{found['name']} has received all {found['cap']} submissions it can read."
            )
        if view["state"] != "open":
            raise WindowClosed(
                f"{found['name']} is {view['state']}: "
                f"it runs {found['opens']} to {found['closes']}."
            )
        raise AppError(
            f"{found['name']} is for " + ", ".join(found["genres"]) + ".",
            [{"field": "genre", "message": "Choose one of the genres this window is open to."}],
        )

    def _release_place(self, window_id: str) -> None:
        self.db.windows.update_one(
            {"_id": window_id, "received": {"$gt": 0}}, {"$inc": {"received": -1, "room": 1}}
        )

    # submissions -----------------------------------------------------------------------
    def submit(self, body: SubmissionIn, idempotency_key: str | None) -> tuple[dict, bool]:
        """Returns (response, created). A repeated Idempotency-Key replays the first
        response instead of taking a second place in the window."""
        if idempotency_key:
            previous = self.db.idempotency.find_one({"_id": f"submit:{idempotency_key}"})
            if previous is not None:
                return previous["response"], False
        key = title_key(body.title)
        if self.db.authors.find_one({"window": body.window, "email": body.email, "title_key": key}):
            raise Conflict("You've already sent us this book in this window.")

        number = self._reserve_place(body.window, body.genre)
        ref = f"{body.window.upper().replace('-', '')[:6]}-{number:04d}"
        token = new_status_token()
        now = self.clock.now()
        try:
            self.db.authors.insert_one(
                {
                    "_id": ref,
                    "window": body.window,
                    "name": body.author_name,
                    "email": body.email,
                    "title_key": key,
                    "token_hash": digest(token),
                }
            )
        except DuplicateKeyError as exc:
            self._release_place(body.window)
            raise Conflict("You've already sent us this book in this window.") from exc
        try:
            self.db.submissions.insert_one(
                {
                    "_id": ref,
                    "window": body.window,
                    "title": body.title,
                    "genre": body.genre,
                    "words": body.words,
                    "pitch": body.pitch,
                    "opening": body.opening,
                    "opening_words": word_count(body.opening),
                    "status": "received",
                    "priority": 1,
                    "received_at": now,
                    "reads": [],
                    "read_by": [],
                    "history": [{"status": "received", "at": now}],
                }
            )
        except Exception:
            self.db.authors.delete_one({"_id": ref})
            self._release_place(body.window)
            raise
        response = {"ref": ref, "token": token, "status": workflow.author_status("received")}
        if idempotency_key:
            # If a concurrent retry stored its answer first, keep that one.
            with contextlib.suppress(DuplicateKeyError):
                self.db.idempotency.insert_one(
                    {"_id": f"submit:{idempotency_key}", "response": response, "created": now}
                )
        log.info("submitted", extra={"fields": {"ref": ref, "window": body.window}})
        return response, True

    def _authorised(self, ref: str, token: str) -> dict:
        author = self.db.authors.find_one({"_id": ref.strip().upper()})
        # Same message for "no such ref" and "wrong token": a ref alone reveals nothing.
        if author is None or not same(author["token_hash"], digest(token)):
            raise Unauthorised("That reference and token don't match a submission.")
        return author

    def status(self, ref: str, token: str) -> dict:
        author = self._authorised(ref, token)
        sub = self.db.submissions.find_one({"_id": author["_id"]})
        if sub is None:
            raise NotFound("That submission has been removed.")
        return self._author_view(sub)

    def withdraw(self, ref: str, token: str) -> dict:
        author = self._authorised(ref, token)
        now = self.clock.now()
        live = [s for s in workflow.STATUSES if "withdrawn" in workflow.TRANSITIONS[s]]
        sub = self.db.submissions.find_one_and_update(
            {"_id": author["_id"], "status": {"$in": live}},
            {
                "$set": {"status": "withdrawn"},
                "$unset": {"lease": ""},
                "$push": {"history": {"status": "withdrawn", "at": now}},
            },
            return_document=ReturnDocument.AFTER,
        )
        if sub is None:
            raise Conflict("This submission has already had an answer, so it can't be withdrawn.")
        self.db.events.insert_one({"ref": sub["_id"], "at": now, "to": "withdrawn", "by": "author"})
        return self._author_view(sub)

    def _author_view(self, sub: dict) -> dict:
        seen: list[dict] = []
        for step in sub["history"]:
            view = workflow.author_status(step["status"])
            if seen and seen[-1]["label"] == view["label"]:
                continue  # readers' internal steps look the same from outside
            seen.append({"label": view["label"], "on": _day(step["at"])})
        return {
            "ref": sub["_id"],
            "title": sub["title"],
            "genre": sub["genre"],
            "received": _day(sub["received_at"]),
            "status": workflow.author_status(sub["status"]),
            "timeline": seen,
        }


def _day(value: Any) -> str:
    return value.date().isoformat() if isinstance(value, datetime) else str(value)

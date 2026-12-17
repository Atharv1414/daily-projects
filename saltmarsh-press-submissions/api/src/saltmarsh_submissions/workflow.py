"""The manuscript lifecycle as an explicit state machine, plus what authors are told."""

from __future__ import annotations

from .errors import InvalidTransition

STATUSES = (
    "received",
    "reading",
    "tiebreak",
    "editor",
    "full_requested",
    "declined",
    "accepted",
    "withdrawn",
)
READABLE = ("received", "reading", "tiebreak")
FINAL = ("declined", "accepted", "withdrawn")

TRANSITIONS: dict[str, set[str]] = {
    "received": {"reading", "withdrawn"},
    "reading": {"reading", "tiebreak", "editor", "withdrawn"},
    "tiebreak": {"editor", "withdrawn"},
    "editor": {"full_requested", "declined", "withdrawn"},
    "full_requested": {"accepted", "declined", "withdrawn"},
    "declined": set(),
    "accepted": set(),
    "withdrawn": set(),
}

# What an author sees. Readers' scores and the tiebreak are internal.
AUTHOR_VIEW: dict[str, tuple[str, str]] = {
    "received": ("Received", "Your opening pages are in the queue for a first read."),
    "reading": ("Being read", "Our readers are reading your opening pages."),
    "tiebreak": ("Being read", "Our readers are reading your opening pages."),
    "editor": ("With an editor", "An editor is looking at your pages and our readers' notes."),
    "full_requested": (
        "Full manuscript requested",
        "We'd love to read the whole book. Please reply to our email with it.",
    ),
    "declined": ("Not for us", "Thank you for letting us read it. It isn't right for our list."),
    "accepted": ("Offer made", "We want to publish your book. An editor will call you."),
    "withdrawn": ("Withdrawn", "You withdrew this submission."),
}


def check(current: str, target: str) -> None:
    if target not in TRANSITIONS.get(current, set()):
        raise InvalidTransition(f"A manuscript can't go from '{current}' to '{target}'.")


def author_status(status: str) -> dict[str, str]:
    label, explanation = AUTHOR_VIEW[status]
    return {"label": label, "explanation": explanation}

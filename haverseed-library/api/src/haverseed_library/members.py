"""Library cards. The card number is the secret, so only its hash is stored."""

from __future__ import annotations

import hashlib

from pymongo.database import Database

from .errors import Forbidden, Unauthorised


def card_hash(card: str) -> str:
    return hashlib.sha256(card.strip().upper().encode()).hexdigest()


def member_for(db: Database, authorization: str | None) -> dict:
    scheme, _, card = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not card.strip():
        raise Unauthorised("Please enter your library card number.")
    member = db.members.find_one({"card_hash": card_hash(card)})
    if member is None:
        raise Unauthorised("We do not recognise that card number. It looks like HAV-FERN-2041.")
    return member


def require_librarian(member: dict) -> dict:
    if member["role"] != "librarian":
        raise Forbidden("This page is for librarians.")
    return member

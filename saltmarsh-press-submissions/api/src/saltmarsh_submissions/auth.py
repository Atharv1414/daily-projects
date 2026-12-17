"""Bearer tokens for readers and editors, and the private token an author gets."""

from __future__ import annotations

import hashlib
import hmac
import secrets

from pymongo.database import Database

from .errors import Forbidden, Unauthorised

# No 0/O, 1/I/L: the token is read off a screen and typed back.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def digest(token: str) -> str:
    return hashlib.sha256(token.strip().upper().encode()).hexdigest()


def new_status_token() -> str:
    chars = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{chars[:4]}-{chars[4:]}"


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a, b)


def reader_for(db: Database, header: str | None, *, editor: bool = False) -> dict:
    if not header or not header.lower().startswith("bearer "):
        raise Unauthorised("Sign in with your reader token.")
    person = db.readers.find_one({"token_hash": digest(header[7:])})
    if person is None:
        raise Unauthorised("We don't recognise that reader token.")
    if editor and person["role"] != "editor":
        raise Forbidden("Only editors can do that.")
    return person

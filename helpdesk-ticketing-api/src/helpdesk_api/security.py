"""Password hashing (salted PBKDF2-HMAC-SHA256) and JWT access tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

import jwt

from .config import Settings
from .errors import NotAuthenticated

_ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str, iterations: int = 210_000) -> str:
    """Return ``pbkdf2_sha256$<iterations>$<salt>$<hash>``, with a fresh 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    encode = base64.b64encode
    return f"{_ALGORITHM}${iterations}${encode(salt).decode()}${encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of ``password`` against a stored hash."""
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$")
    except ValueError:
        return False
    if algorithm != _ALGORITHM:
        return False
    salt = base64.b64decode(salt_b64)
    expected = base64.b64decode(digest_b64)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iterations))
    return hmac.compare_digest(actual, expected)


def create_access_token(user_id: int, role: str, settings: Settings, now: datetime) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.token_ttl_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str, settings: Settings, now: datetime) -> int:
    """Return the user id in a valid token; raise :class:`NotAuthenticated` otherwise.

    Expiry is checked against the injected clock rather than the wall clock, so tests can move time.
    """
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "require": ["sub", "exp"],
            },
        )
    except jwt.PyJWTError as exc:
        raise NotAuthenticated("invalid token") from exc
    if int(payload["exp"]) <= int(now.timestamp()):
        raise NotAuthenticated("token has expired", code="token_expired")
    return int(payload["sub"])

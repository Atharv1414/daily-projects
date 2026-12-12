"""Rider PINs, signed session tokens, tracking codes and a login lockout.

Tokens are ``base64url(payload).base64url(HMAC-SHA256)``: small, stateless and enough for
a rider app. PINs are stored as salted PBKDF2 hashes; repeated wrong PINs lock the rider
out for a while so a four-digit PIN cannot be brute-forced through the API.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
from collections import defaultdict, deque
from datetime import datetime, timedelta

from .errors import Unauthorised

PBKDF2_ROUNDS = 120_000
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O, U: easy to read out on a phone


def hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), PBKDF2_ROUNDS).hex()


def new_salt() -> str:
    return secrets.token_hex(16)


def verify_pin(pin: str, salt: str, expected_hash: str) -> bool:
    return hmac.compare_digest(hash_pin(pin, salt), expected_hash)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(secret: str, rider_id: int, now: datetime, ttl: timedelta) -> str:
    payload = json.dumps(
        {"rid": rider_id, "exp": int((now + ttl).timestamp())}, separators=(",", ":")
    ).encode()
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(sig)}"


def read_token(secret: str, token: str, now: datetime) -> int:
    """Returns the rider id, or raises Unauthorised."""
    try:
        payload_text, sig_text = token.split(".", 1)
        payload = _unb64(payload_text)
        sig = _unb64(sig_text)
    except (ValueError, TypeError) as exc:
        raise Unauthorised("malformed token") from exc
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expected):
        raise Unauthorised("token signature does not match")
    try:
        claims = json.loads(payload)
        rider_id, expires = int(claims["rid"]), int(claims["exp"])
    except (ValueError, KeyError, TypeError) as exc:
        raise Unauthorised("malformed token") from exc
    if now.timestamp() >= expires:
        raise Unauthorised("token has expired; sign in again")
    return rider_id


def check_digit(body: str) -> str:
    """A position-weighted mod-31 check character. It catches every single-character typo
    and every swap of neighbouring characters, except mix-ups between 0 and Z."""
    total = sum((i + 1) * CROCKFORD.index(ch) for i, ch in enumerate(body))
    return CROCKFORD[total % 31]  # 31 is prime, so small position weights do not cancel


def new_tracking_code(rng: secrets.SystemRandom | None = None) -> str:
    pick = (rng or secrets.SystemRandom()).choice
    body = "".join(pick(CROCKFORD) for _ in range(5))
    return f"SS-{body}{check_digit(body)}"


def normalise_tracking_code(raw: str) -> str | None:
    """Uppercases, maps look-alikes (O->0, I/L->1), and validates the check character."""
    text = raw.strip().upper().replace(" ", "").replace("-", "")
    if text.startswith("SS"):
        text = text[2:]
    text = text.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))
    if len(text) != 6 or any(ch not in CROCKFORD for ch in text):
        return None
    body, check = text[:5], text[5]
    if check_digit(body) != check:
        return None
    return f"SS-{body}{check}"


class LoginThrottle:
    """Sliding-window count of failed logins per rider, in memory (one API process)."""

    def __init__(self, max_failures: int, window: timedelta) -> None:
        self.max_failures = max_failures
        self.window = window
        self._failures: dict[int, deque[datetime]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, rider_id: int, now: datetime) -> deque[datetime]:
        q = self._failures[rider_id]
        while q and now - q[0] >= self.window:
            q.popleft()
        return q

    def locked(self, rider_id: int, now: datetime) -> bool:
        with self._lock:
            return len(self._trim(rider_id, now)) >= self.max_failures

    def record_failure(self, rider_id: int, now: datetime) -> None:
        with self._lock:
            self._trim(rider_id, now).append(now)

    def reset(self, rider_id: int) -> None:
        with self._lock:
            self._failures.pop(rider_id, None)

"""Pledge references and withdraw codes, staff tokens, login lockout and rate limiting.

* A pledge reference (``BF-7K3M9Q``) is public; the six-character withdraw code is shown
  once and stored only as an HMAC, so a database leak does not let anyone withdraw pledges.
* Staff tokens are ``base64url(payload).base64url(HMAC-SHA256)``: small and stateless.
* Both limiters are in-process sliding windows: right for one API instance, documented as a
  limitation for a scaled-out deployment.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta

from .errors import TooManyRequests, Unauthorised

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # no I, L, O, U: easy to read out on the phone


def new_code(length: int, rng: secrets.SystemRandom | None = None) -> str:
    pick = rng.choice if rng else secrets.choice
    return "".join(pick(CROCKFORD) for _ in range(length))


def new_reference(rng=None) -> str:
    return "BF-" + new_code(6, rng)


def withdraw_hash(secret: str, reference: str, code: str) -> str:
    message = f"{reference}:{code.strip().upper()}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def check_withdraw_code(secret: str, reference: str, code: str, expected: str) -> bool:
    return hmac.compare_digest(withdraw_hash(secret, reference, code), expected)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(secret: str, subject: str, ttl: timedelta, now: datetime) -> str:
    payload = json.dumps({"sub": subject, "exp": int((now + ttl).timestamp())}).encode()
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(sig)}"


def read_token(secret: str, token: str, now: datetime) -> str:
    try:
        payload_part, sig_part = token.split(".", 1)
        payload = _unb64(payload_part)
        sig = _unb64(sig_part)
    except (ValueError, TypeError) as exc:
        raise Unauthorised("That sign-in token is not valid.") from exc
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expected):
        raise Unauthorised("That sign-in token is not valid.")
    data = json.loads(payload)
    if data["exp"] < now.timestamp():
        raise Unauthorised("Your session has expired. Sign in again.")
    return str(data["sub"])


class SlidingWindow:
    """At most ``limit`` events per ``window`` seconds per key."""

    def __init__(
        self, limit: int, window: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, message: str) -> None:
        now = self.clock()
        with self._lock:
            q = self._events[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(q[0] + self.window - now) + 1
                raise TooManyRequests(f"{message} Try again in {retry} seconds.")
            q.append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)


def pin_matches(supplied: str, expected: str) -> bool:
    return hmac.compare_digest(supplied.encode(), expected.encode())

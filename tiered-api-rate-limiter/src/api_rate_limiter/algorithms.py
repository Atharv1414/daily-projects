"""Five rate-limiting algorithms as pure functions of (state, now, cost).

Every algorithm takes the state it stored last time (or ``None`` for a new client), the
current time in seconds and the cost of the request, and returns a :class:`Decision`
plus the state to store. Nothing here touches a clock, a lock or a database, which is
what makes the algorithms easy to test exhaustively and safe to run inside one storage
transaction (see :mod:`api_rate_limiter.limiter`).

The state is a plain JSON-serialisable ``dict`` so any key-value store can hold it.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

State = dict[str, Any]

# Tolerance for float comparisons: epoch timestamps carry ~1e-7 s of rounding error.
_EPS = 1e-6


@dataclass(frozen=True)
class Decision:
    """Outcome of checking one request against one rule.

    Attributes:
        allowed: whether the request may proceed.
        limit: the rule's limit (requests or cost units per window).
        remaining: cost units still available right now after this request.
        reset_after: seconds until the client is back to a full allowance.
        retry_after: seconds the client must wait before this request would succeed (0 if allowed).
    """

    allowed: bool
    limit: int
    remaining: int
    reset_after: float
    retry_after: float


class Algorithm(ABC):
    """A rate limit of ``limit`` cost units per ``window`` seconds."""

    name: str = "abstract"

    def __init__(self, limit: int, window: float) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if window <= 0:
            raise ValueError("window must be positive")
        self.limit = int(limit)
        self.window = float(window)

    def evaluate(self, state: State | None, now: float, cost: int = 1) -> tuple[Decision, State]:
        """Check a request of ``cost`` units at time ``now``.

        Returns the decision and the state to store. When the request is denied the
        returned state never consumes allowance, so storing it is always safe. A cost of
        zero is a read-only "peek" at the current allowance.
        """
        if cost < 0:
            raise ValueError("cost cannot be negative")
        if cost > self.limit:
            raise ValueError(f"cost {cost} exceeds the limit {self.limit}; the request could never succeed")
        return self._evaluate(state, now, cost)

    @abstractmethod
    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]: ...

    def __repr__(self) -> str:
        return f"{type(self).__name__}(limit={self.limit}, window={self.window:g})"


class FixedWindow(Algorithm):
    """Counter that resets at fixed boundaries (e.g. on the minute).

    Cheapest option (two numbers per client) but lets through up to twice the limit in a
    short burst straddling a boundary.
    """

    name = "fixed_window"

    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]:
        start = math.floor(now / self.window) * self.window
        count = state["count"] if state and state["start"] == start else 0
        reset_after = start + self.window - now
        if count + cost <= self.limit:
            count += cost
            return Decision(True, self.limit, self.limit - count, reset_after, 0.0), {
                "start": start,
                "count": count,
            }
        return Decision(False, self.limit, self.limit - count, reset_after, reset_after), {
            "start": start,
            "count": count,
        }


class SlidingWindowLog(Algorithm):
    """Keeps a timestamp per admitted unit and counts those inside the last window.

    Exact, but memory grows with the limit, so it suits small limits only.
    """

    name = "sliding_window_log"

    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]:
        log = [t for t in (state["log"] if state else []) if t > now - self.window]
        if len(log) + cost <= self.limit:
            log.extend([now] * cost)
            reset_after = log[-1] + self.window - now if log else 0.0
            return Decision(True, self.limit, self.limit - len(log), reset_after, 0.0), {"log": log}
        # The oldest (len + cost - limit) entries must expire before this request fits.
        must_expire = len(log) + cost - self.limit
        retry_after = log[must_expire - 1] + self.window - now
        reset_after = log[-1] + self.window - now
        return Decision(False, self.limit, self.limit - len(log), reset_after, retry_after), {"log": log}


class SlidingWindowCounter(Algorithm):
    """Weighted blend of the previous and current fixed-window counts.

    Three numbers per client, smooths out the fixed-window boundary burst, and errs on
    the strict side when traffic in the previous window was evenly spread.
    """

    name = "sliding_window_counter"

    def _roll(self, state: State | None, now: float) -> tuple[float, int, int]:
        start = math.floor(now / self.window) * self.window
        if not state:
            return start, 0, 0
        if state["start"] == start:
            return start, state["current"], state["previous"]
        if state["start"] == start - self.window:
            return start, 0, state["current"]
        return start, 0, 0

    def _estimate(self, start: float, current: int, previous: int, now: float) -> float:
        weight = 1.0 - (now - start) / self.window
        return previous * weight + current

    def _wait_until_fits(self, start: float, current: int, previous: int, now: float, cost: int) -> float:
        """Seconds until ``estimate + cost <= limit`` assuming no other traffic."""
        headroom = self.limit - current - cost
        if headroom >= 0 and previous > 0:
            # Solve previous * (1 - e / w) <= headroom for elapsed e within this window.
            elapsed = self.window * (1.0 - headroom / previous)
            return max(0.0, start + elapsed - now)
        # Must roll into the next window, where today's "current" becomes "previous".
        to_next = start + self.window - now
        headroom = self.limit - cost
        if current <= headroom:
            return to_next
        elapsed = self.window * (1.0 - headroom / current)
        return to_next + elapsed

    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]:
        start, current, previous = self._roll(state, now)
        estimate = self._estimate(start, current, previous, now)
        allowed = estimate + cost <= self.limit + _EPS
        if allowed:
            current += cost
            estimate += cost
        remaining = max(0, math.floor(self.limit - estimate + _EPS))
        # A full allowance returns once both windows have drained.
        reset_after = start + self.window - now + (self.window if current else 0.0)
        retry_after = 0.0 if allowed else self._wait_until_fits(start, current, previous, now, cost)
        new_state = {"start": start, "current": current, "previous": previous}
        return Decision(allowed, self.limit, remaining, reset_after, retry_after), new_state


class TokenBucket(Algorithm):
    """Bucket of ``limit`` tokens refilled continuously at ``limit / window`` per second.

    Allows bursts up to the bucket size and then a steady rate; two numbers per client.
    """

    name = "token_bucket"

    @property
    def rate(self) -> float:
        return self.limit / self.window

    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]:
        if state:
            elapsed = max(0.0, now - state["updated"])
            tokens = min(float(self.limit), state["tokens"] + elapsed * self.rate)
        else:
            tokens = float(self.limit)
        allowed = tokens + _EPS >= cost
        if allowed:
            tokens = max(0.0, tokens - cost)
        retry_after = 0.0 if allowed else (cost - tokens) / self.rate
        reset_after = (self.limit - tokens) / self.rate
        remaining = math.floor(tokens + _EPS)
        return Decision(allowed, self.limit, remaining, reset_after, retry_after), {
            "tokens": tokens,
            "updated": now,
        }


class GCRA(Algorithm):
    """Generic Cell Rate Algorithm: a token bucket stored as one timestamp.

    Keeps only the "theoretical arrival time" (TAT). Behaves exactly like
    :class:`TokenBucket` with the same limit and window, with less state and no
    floating-point refill drift.
    """

    name = "gcra"

    @property
    def interval(self) -> float:
        """Emission interval: seconds per cost unit at the sustained rate."""
        return self.window / self.limit

    def _evaluate(self, state: State | None, now: float, cost: int) -> tuple[Decision, State]:
        tat = max(state["tat"] if state else now, now)
        new_tat = tat + self.interval * cost
        allow_at = new_tat - self.window
        if now + _EPS >= allow_at:
            remaining = math.floor((now - allow_at) / self.interval + _EPS)
            return Decision(True, self.limit, remaining, new_tat - now, 0.0), {"tat": new_tat}
        remaining = math.floor((now - (tat - self.window)) / self.interval + _EPS)
        return Decision(False, self.limit, max(0, remaining), tat - now, allow_at - now), {"tat": tat}


ALGORITHMS: dict[str, type[Algorithm]] = {
    cls.name: cls for cls in (FixedWindow, SlidingWindowLog, SlidingWindowCounter, TokenBucket, GCRA)
}


def build(name: str, limit: int, window: float) -> Algorithm:
    """Create an algorithm by its config name, e.g. ``build("gcra", 10, 1)``."""
    try:
        return ALGORITHMS[name](limit, window)
    except KeyError:
        known = ", ".join(sorted(ALGORITHMS))
        raise ValueError(f"unknown algorithm {name!r}; expected one of: {known}") from None

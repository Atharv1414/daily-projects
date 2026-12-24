"""How many advisers does a given demand need?

Calls arrive at random and callers hang up, so the answer is a queue, not a division. This is the
Erlang A model (Palm, 1957; formulas after Zeltyn and Mandelbaum, 2005): Poisson arrivals,
exponential handling times, n advisers and exponential patience.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from . import config as c


@dataclass(frozen=True)
class Queue:
    answered_in_time: float  # share of all callers answered within the target
    abandoned: float
    waits: float  # share who wait at all
    occupancy: float


def erlang_a(
    per_hour: float,
    handle_minutes: float,
    agents: int,
    patience_minutes: float = c.PATIENCE_MINUTES,
    within_seconds: float = c.ANSWER_SECONDS,
) -> Queue:
    if per_hour < 0 or handle_minutes <= 0 or agents < 1 or patience_minutes <= 0:
        raise ValueError("needs a non-negative rate, positive times and at least one adviser")
    if per_hour == 0:
        return Queue(1.0, 0.0, 0.0, 0.0)
    arrive, serve, leave = per_hour / 60, 1 / handle_minutes, 1 / patience_minutes
    # Sum of (load^j / j!) relative to its last term, built backwards so nothing overflows.
    load = arrive / serve
    total = term = 1.0
    for j in range(agents - 1, 0, -1):
        term *= j / load
        total += term
    # J is the integral of exp(arrive * H(x) - n * serve * x), with H(x) = (1 - e^-leave x) / leave.
    within = within_seconds / 60
    # Points spread out with time: the integrand is quick at first and may have a long tail.
    end = max(within * 2, 12 * patience_minutes, 40 / (agents * serve))
    x = np.concatenate([np.linspace(0, within, 201), np.geomspace(within, end, 2400)[1:]])
    density = np.exp(arrive * -np.expm1(-leave * x) / leave - agents * serve * x)
    j_all = np.trapezoid(density, x)
    served_soon = np.trapezoid((density * np.exp(-leave * x))[:201], x[:201])
    scale = total + arrive * j_all
    waits = arrive * j_all / scale
    abandoned = float(np.clip((1 + (arrive - agents * serve) * j_all) / scale, 0, 1))
    return Queue(
        answered_in_time=float(min(1.0, 1 - waits + arrive * served_soon / scale)),
        abandoned=abandoned,
        waits=float(waits),
        occupancy=float(load * (1 - abandoned) / agents),
    )


@lru_cache(maxsize=100_000)
def _agents(per_hour_x10: int, minutes_x100: int, target: float) -> int:
    per_hour, minutes = per_hour_x10 / 10, minutes_x100 / 100
    low, high = 1, max(2, int(per_hour * minutes / 60) + 2)
    while erlang_a(per_hour, minutes, high).answered_in_time < target:
        low, high = high, high * 2
    while low < high:
        middle = (low + high) // 2
        if erlang_a(per_hour, minutes, middle).answered_in_time >= target:
            high = middle
        else:
            low = middle + 1
    return high


def agents_needed(per_hour: float, minutes: float, target: float = c.SERVICE_LEVEL) -> int:
    """Fewest advisers that meet the service level."""
    if per_hour <= 0:
        return 0
    # Rounded up a touch, so the cache is shared and the answer is never short.
    return _agents(int(np.ceil(per_hour * 10)), int(np.ceil(minutes * 100)), target)


def simulate(
    per_hour: float, minutes: float, agents: int, calls: int = 60_000, seed: int = 1
) -> Queue:
    """The same queue, call by call: an independent check on the formulas."""
    rng = np.random.default_rng(seed)
    arrivals = np.cumsum(rng.exponential(60 / per_hour, calls))
    handle = rng.exponential(minutes, calls)
    patience = rng.exponential(c.PATIENCE_MINUTES, calls)
    free = [0.0] * agents
    heapq.heapify(free)
    in_time = lost = waited = 0
    busy = 0.0
    for at, need, wait_for in zip(arrivals, handle, patience, strict=True):
        wait = max(0.0, free[0] - at)
        waited += wait > 0
        if wait > wait_for:
            lost += 1
            continue
        heapq.heapreplace(free, at + wait + need)
        busy += need
        in_time += wait * 60 <= c.ANSWER_SECONDS
    return Queue(in_time / calls, lost / calls, waited / calls, busy / (agents * arrivals[-1]))


@dataclass(frozen=True)
class Profile:
    """Average calls per hour by month, weekday and half hour, and the work that doesn't queue."""

    calls_per_hour: np.ndarray  # month x weekday x slot
    days: np.ndarray  # open days in each month x weekday cell
    call_minutes: float
    offline_hours: float  # chat and email, per year


def build_profile(df: pd.DataFrame, days: np.ndarray) -> Profile:
    calls = df[df["channel"] == "phone"]
    at = calls["started_at"].dt
    slot = (at.hour - c.OPEN_HOUR) * 2 + at.minute // 30
    counts = np.zeros((12, 5, c.SLOTS_PER_DAY))
    np.add.at(counts, (at.month - 1, at.day_of_week, slot), 1)
    index = pd.DatetimeIndex(days)
    open_days = np.zeros((12, 5))
    np.add.at(open_days, (index.month - 1, index.day_of_week), 1)
    offline = df[df["channel"] != "phone"].groupby("channel")["handle_minutes"].sum() / 60
    return Profile(
        calls_per_hour=counts / open_days[:, :, None] * 2,
        days=open_days,
        call_minutes=float(calls["handle_minutes"].mean()),
        offline_hours=float(offline.get("email", 0) + offline.get("chat", 0) / c.CHAT_AT_ONCE),
    )


def fte(profile: Profile, volume: float = 1.0, minutes: float = 1.0) -> float:
    """Full-time advisers needed over a year, if volume and handling time are scaled."""
    if volume < 0 or minutes <= 0:
        raise ValueError("volume can't be negative and minutes must be positive")
    handle = profile.call_minutes * minutes
    per_day = np.zeros(profile.days.shape)
    for month in range(12):
        for weekday in range(5):
            rates = profile.calls_per_hour[month, weekday] * volume
            per_day[month, weekday] = sum(agents_needed(r, handle) for r in rates) / 2
    phone_hours = float((per_day * profile.days).sum())
    offline = profile.offline_hours * volume * minutes / c.OFFLINE_OCCUPANCY
    paid_hours = c.HOURS_PER_WEEK * 52 * (1 - c.SHRINKAGE)
    return (phone_hours + offline) / paid_hours


class StaffingCurve:
    """`fte` tabulated by workload, so a Monte Carlo can look it up thousands of times.

    Fewer calls and shorter calls aren't quite the same to a queue, but over the range the options
    cover, the difference is under one adviser (a test checks it).
    """

    def __init__(self, profile: Profile, low: float = 0.4, high: float = 1.3, points: int = 19):
        self.loads = np.linspace(low, high, points)
        self.staff = np.array([fte(profile, volume=x) for x in self.loads])

    def __call__(self, load: float | np.ndarray) -> np.ndarray:
        load = np.asarray(load, dtype=float)
        if load.min() < self.loads[0] or load.max() > self.loads[-1]:
            raise ValueError("workload outside the range the curve was built for")
        return np.interp(load, self.loads, self.staff)

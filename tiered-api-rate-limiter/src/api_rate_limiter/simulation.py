"""Traffic simulations that compare the five algorithms and test the stores under contention.

``compare`` replays seeded synthetic traffic against each algorithm with the same limit and
reports what got through. The key measure is the *peak* number of requests admitted in any
rolling window: an ideal limiter of 100 per minute never admits more than 100 in any 60
seconds, wherever the window starts.
"""

from __future__ import annotations

import json
import random
import tempfile
import threading
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from .algorithms import ALGORITHMS, build
from .config import Plan, Rule
from .limiter import RateLimiter
from .storage import MemoryStore, SQLiteStore, Store


@dataclass(frozen=True)
class AlgorithmResult:
    algorithm: str
    allowed: int
    denied: int
    peak_in_window: int
    peak_in_second: int
    state_bytes: int


def boundary_burst(limit: int, window: float) -> list[float]:
    """``limit`` requests in the second before a window boundary and ``limit`` in the second after."""
    edge = window
    before = [edge - 1 + i / limit for i in range(limit)]
    after = [edge + i / limit for i in range(limit)]
    return before + after


def scraper_traffic(seed: int = 42, duration: float = 600.0) -> list[float]:
    """A well-behaved app (Poisson, ~0.8 req/s) sharing a key with a bursty scraper.

    Every 90 seconds the scraper fires 80 requests in 2 seconds.
    """
    rng = random.Random(seed)
    times: list[float] = []
    t = 0.0
    while True:
        t += rng.expovariate(0.8)
        if t >= duration:
            break
        times.append(t)
    start = 30.0
    while start < duration:
        times.extend(start + rng.uniform(0, 2) for _ in range(80))
        start += 90
    return sorted(times)


def peak_in_window(times: list[float], window: float) -> int:
    """Most timestamps inside any half-open window ``(t - window, t]``."""
    ordered = sorted(times)
    best = 0
    for i, t in enumerate(ordered):
        first = bisect_right(ordered, t - window)
        best = max(best, i + 1 - first)
    return best


def run_algorithm(name: str, times: list[float], limit: int, window: float) -> AlgorithmResult:
    algorithm = build(name, limit, window)
    state = None
    admitted: list[float] = []
    for t in times:
        decision, new_state = algorithm.evaluate(state, t, 1)
        if decision.allowed:
            state = new_state
            admitted.append(t)
    return AlgorithmResult(
        algorithm=name,
        allowed=len(admitted),
        denied=len(times) - len(admitted),
        peak_in_window=peak_in_window(admitted, window),
        peak_in_second=peak_in_window(admitted, 1.0),
        state_bytes=len(json.dumps(state or {}, separators=(",", ":"))),
    )


def compare(times: list[float], limit: int = 100, window: float = 60.0) -> list[AlgorithmResult]:
    """Run every algorithm over the same traffic."""
    return [run_algorithm(name, times, limit, window) for name in ALGORITHMS]


def contention(
    store: Store | None = None, threads: int = 8, requests_per_thread: int = 50, limit: int = 100
) -> int:
    """Fire ``threads x requests_per_thread`` simultaneous requests at one client.

    Every request is stamped with the same instant, so a correct store admits exactly
    ``limit`` of them no matter how the threads interleave. Returns the number admitted.
    """
    plan = Plan("contention", (Rule("burst", build("gcra", limit, 60)),))
    owns_dir = store is None
    tmp = tempfile.TemporaryDirectory() if owns_dir else None
    if store is None:
        assert tmp is not None
        store = SQLiteStore(Path(tmp.name) / "contention.db")
    limiter = RateLimiter(store)
    admitted = 0
    lock = threading.Lock()
    barrier = threading.Barrier(threads)

    def worker() -> None:
        nonlocal admitted
        barrier.wait()
        for _ in range(requests_per_thread):
            if limiter.check("scraper", plan, now=1_000.0).allowed:
                with lock:
                    admitted += 1

    pool = [threading.Thread(target=worker) for _ in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    if tmp is not None:
        tmp.cleanup()
    return admitted


def format_table(results: list[AlgorithmResult], limit: int) -> str:
    header = (
        f"{'algorithm':<24}{'allowed':>8}{'denied':>8}{'peak/60s':>10}{'over limit':>12}"
        f"{'peak/1s':>9}{'state bytes':>13}"
    )
    rows = [header, "-" * len(header)]
    for r in results:
        over = r.peak_in_window - limit
        rows.append(
            f"{r.algorithm:<24}{r.allowed:>8}{r.denied:>8}{r.peak_in_window:>10}"
            f"{(f'+{over}' if over > 0 else '0'):>12}{r.peak_in_second:>9}{r.state_bytes:>13}"
        )
    return "\n".join(rows)


__all__ = [
    "AlgorithmResult",
    "MemoryStore",
    "boundary_burst",
    "compare",
    "contention",
    "format_table",
    "peak_in_window",
    "run_algorithm",
    "scraper_traffic",
]

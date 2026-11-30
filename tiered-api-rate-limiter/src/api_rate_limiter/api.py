"""FastAPI app: the Northline Rail open data API behind plan-based rate limits.

Every protected route declares the operation it performs (``Depends(charge_journeys)``).
The dependency authenticates the ``X-API-Key`` header, charges the operation's cost against
every rule in the client's plan, and sets the rate-limit headers. Over-limit requests get
``429 Too Many Requests`` with ``Retry-After``.
"""

from __future__ import annotations

import math
import threading
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from . import __version__, rail_data
from .config import Client, Settings
from .limiter import RateLimiter, Verdict
from .storage import MemoryStore, Store

Clock = Callable[[], float]


class ApiError(Exception):
    """An error rendered as ``{"error": {"code", "message", ...}}``."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        headers: dict[str, str] | None = None,
        **extra: object,
    ) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.headers = headers or {}
        self.extra = extra


class Metrics:
    """Thread-safe counters exposed in Prometheus text format at ``/metrics``."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: Counter[tuple[str, str, str]] = Counter()
        self.denials: Counter[tuple[str, str]] = Counter()

    def record(self, client: Client, verdict: Verdict) -> None:
        outcome = "allowed" if verdict.allowed else "denied"
        with self._lock:
            self.requests[(client.client_id, client.plan, outcome)] += 1
            if not verdict.allowed:
                self.denials[(client.plan, verdict.binding.rule.name)] += 1

    def render(self) -> str:
        lines = [
            "# HELP ratelimit_requests_total Requests checked by the rate limiter.",
            "# TYPE ratelimit_requests_total counter",
        ]
        with self._lock:
            for (client, plan, outcome), n in sorted(self.requests.items()):
                lines.append(
                    f'ratelimit_requests_total{{client="{client}",plan="{plan}",outcome="{outcome}"}} {n}'
                )
            lines += [
                "# HELP ratelimit_denials_total Requests denied, by the rule that blocked them.",
                "# TYPE ratelimit_denials_total counter",
            ]
            for (plan, rule), n in sorted(self.denials.items()):
                lines.append(f'ratelimit_denials_total{{plan="{plan}",rule="{rule}"}} {n}')
        return "\n".join(lines) + "\n"


def rate_limit_headers(verdict: Verdict) -> dict[str, str]:
    """Standard headers for a verdict.

    ``RateLimit-Policy`` / ``RateLimit`` follow the IETF httpapi rate-limit headers draft;
    the ``X-RateLimit-*`` trio is what most existing client libraries already understand.
    """
    binding = verdict.binding
    reset = math.ceil(binding.decision.reset_after)
    policy = ", ".join(
        f'"{r.rule.name}";q={r.rule.algorithm.limit};w={r.rule.algorithm.window:g}' for r in verdict.results
    )
    headers = {
        "RateLimit-Policy": policy,
        "RateLimit": f'"{binding.rule.name}";r={binding.decision.remaining};t={reset}',
        "X-RateLimit-Limit": str(binding.decision.limit),
        "X-RateLimit-Remaining": str(binding.decision.remaining),
        "X-RateLimit-Reset": str(reset),
    }
    if not verdict.allowed:
        headers["Retry-After"] = str(max(1, math.ceil(verdict.retry_after)))
    return headers


def create_app(settings: Settings, store: Store | None = None, clock: Clock = time.time) -> FastAPI:
    """Build the app. Inject ``store`` and ``clock`` to share state or control time in tests."""
    app = FastAPI(
        title="Northline Rail Open Data API",
        version=__version__,
        description="Station, departure and journey data with tiered, cost-based rate limits.",
    )
    limiter = RateLimiter(store if store is not None else MemoryStore())
    metrics = Metrics()
    app.state.settings, app.state.limiter, app.state.metrics, app.state.clock = (
        settings,
        limiter,
        metrics,
        clock,
    )

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        body = {"error": {"code": exc.code, "message": exc.message, **exc.extra}}
        return JSONResponse(body, status_code=exc.status, headers=exc.headers)

    def authenticate(x_api_key: str | None = Header(default=None)) -> Client:
        if not x_api_key:
            raise ApiError(401, "missing_api_key", "Send your API key in the X-API-Key header.")
        client = settings.client_for(x_api_key)
        if client is None:
            raise ApiError(401, "invalid_api_key", "That API key is not recognised.")
        return client

    def rate_limit(operation: str) -> Callable[..., Client]:
        cost = settings.cost_of(operation)

        def dependency(response: Response, client: Client = Depends(authenticate)) -> Client:
            plan = settings.plans[client.plan]
            verdict = limiter.check(client.client_id, plan, clock(), cost)
            metrics.record(client, verdict)
            headers = rate_limit_headers(verdict)
            if not verdict.allowed:
                rule = verdict.binding.rule.name
                raise ApiError(
                    429,
                    "rate_limited",
                    f"The '{rule}' limit of your {plan.name} plan is used up; retry later.",
                    headers=headers,
                    rule=rule,
                    retry_after_seconds=round(verdict.retry_after, 3),
                )
            response.headers.update(headers)
            return client

        return dependency

    charge_stations = rate_limit("stations")
    charge_departures = rate_limit("departures")
    charge_journeys = rate_limit("journeys")
    charge_usage = rate_limit("usage")

    def now() -> datetime:
        return datetime.fromtimestamp(clock(), tz=timezone.utc)

    def station(crs: str) -> str:
        code = crs.upper()
        if code not in rail_data.STATIONS:
            raise ApiError(404, "unknown_station", f"No station with CRS code {crs!r}.")
        return code

    @app.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/metrics", tags=["ops"], response_class=PlainTextResponse)
    def prometheus_metrics() -> str:
        return metrics.render()

    @app.get("/v1/stations", tags=["rail"])
    def list_stations(_: Client = Depends(charge_stations)) -> dict[str, object]:
        return {"stations": rail_data.stations()}

    @app.get("/v1/departures/{crs}", tags=["rail"])
    def departure_board(crs: str, _: Client = Depends(charge_departures)) -> dict[str, object]:
        code = station(crs)
        return {"station": rail_data.STATIONS[code], "departures": rail_data.departures(code, now())}

    @app.get("/v1/journeys", tags=["rail"])
    def journey_search(
        origin: str, destination: str, _: Client = Depends(charge_journeys)
    ) -> dict[str, object]:
        a, b = station(origin), station(destination)
        if a == b:
            raise ApiError(422, "same_station", "Origin and destination must differ.")
        return {"origin": a, "destination": b, "journeys": rail_data.journeys(a, b, now())}

    @app.get("/v1/usage", tags=["account"])
    def usage(client: Client = Depends(charge_usage)) -> dict[str, object]:
        plan = settings.plans[client.plan]
        verdict = limiter.peek(client.client_id, plan, clock())
        return {
            "client": client.client_id,
            "plan": plan.name,
            "costs": settings.costs,
            "rules": [
                {
                    "rule": r.rule.name,
                    "algorithm": r.rule.algorithm.name,
                    "limit": r.decision.limit,
                    "window_seconds": r.rule.algorithm.window,
                    "remaining": r.decision.remaining,
                    "resets_in_seconds": round(r.decision.reset_after, 3),
                }
                for r in verdict.results
            ],
        }

    return app

import pytest
from fastapi.testclient import TestClient

from api_rate_limiter import config
from api_rate_limiter.api import create_app
from api_rate_limiter.storage import SQLiteStore

FREE = {"X-API-Key": "demo-free-key"}
PRO = {"X-API-Key": "demo-pro-key"}


class FakeClock:
    def __init__(self, start: float = 1_796_040_000.0) -> None:  # 2026-11-30 08:00 UTC
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def client(clock):
    return TestClient(create_app(config.load(), clock=clock))


def test_health_needs_no_key(client):
    assert client.get("/health").json()["status"] == "ok"


@pytest.mark.parametrize(
    "headers, code", [({}, "missing_api_key"), ({"X-API-Key": "stolen"}, "invalid_api_key")]
)
def test_authentication_errors(client, headers, code):
    response = client.get("/v1/stations", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == code


def test_successful_request_carries_rate_limit_headers(client):
    response = client.get("/v1/stations", headers=FREE)
    assert response.status_code == 200
    assert len(response.json()["stations"]) == 8
    h = response.headers
    assert h["RateLimit-Policy"] == '"burst";q=10;w=1, "minute";q=60;w=60, "day";q=2000;w=86400'
    assert h["RateLimit"] == '"burst";r=9;t=1'
    assert (h["X-RateLimit-Limit"], h["X-RateLimit-Remaining"]) == ("10", "9")
    assert "Retry-After" not in h


def test_burst_limit_returns_429_with_retry_after(client, clock):
    statuses = [client.get("/v1/stations", headers=FREE).status_code for _ in range(11)]
    assert statuses == [200] * 10 + [429]
    denied = client.get("/v1/stations", headers=FREE)
    body = denied.json()["error"]
    assert body["code"] == "rate_limited" and body["rule"] == "burst"
    assert body["retry_after_seconds"] == pytest.approx(0.1)
    assert denied.headers["Retry-After"] == "1"
    clock.advance(0.1)
    assert client.get("/v1/stations", headers=FREE).status_code == 200


def test_expensive_operations_cost_more(client):
    # Journeys cost 5: a free key's 10-token burst covers two searches, not three.
    params = {"origin": "LDS", "destination": "YRK"}
    statuses = [client.get("/v1/journeys", params=params, headers=FREE).status_code for _ in range(3)]
    assert statuses == [200, 200, 429]
    assert client.get("/v1/departures/lds", headers=PRO).json()["station"] == "Leeds"


def test_minute_limit_applies_after_bursts_refill(client, clock):
    admitted = 0
    for _ in range(40):
        if client.get("/v1/departures/YRK", headers=FREE).status_code == 200:
            admitted += 2
        clock.advance(0.5)
    assert admitted == 60  # the sliding minute rule caps a free key at 60 units
    denied = client.get("/v1/departures/YRK", headers=FREE)
    assert denied.status_code == 429 and denied.json()["error"]["rule"] == "minute"


def test_plans_are_isolated_per_key(client):
    for _ in range(10):
        client.get("/v1/stations", headers=FREE)
    assert client.get("/v1/stations", headers=FREE).status_code == 429
    assert client.get("/v1/stations", headers=PRO).status_code == 200


def test_usage_endpoint_reports_allowance_without_spending_it(client):
    client.get("/v1/journeys", params={"origin": "MAN", "destination": "SHF"}, headers=FREE)
    first = client.get("/v1/usage", headers=FREE).json()
    second = client.get("/v1/usage", headers=FREE).json()
    assert first == second
    rules = {r["rule"]: r for r in first["rules"]}
    assert rules["burst"]["remaining"] == 5
    assert rules["minute"]["remaining"] == 55
    assert rules["day"]["remaining"] == 1995
    assert first["plan"] == "free" and first["costs"]["journeys"] == 5


def test_validation_errors_are_consistent(client):
    assert client.get("/v1/departures/XXX", headers=PRO).json()["error"]["code"] == "unknown_station"
    same = client.get("/v1/journeys", params={"origin": "LDS", "destination": "lds"}, headers=PRO)
    assert same.status_code == 422 and same.json()["error"]["code"] == "same_station"


def test_responses_are_deterministic(client):
    a = client.get("/v1/departures/NCL", headers=PRO).json()
    b = client.get("/v1/departures/NCL", headers=PRO).json()
    assert a == b and len(a["departures"]) == 8


def test_metrics_count_outcomes_by_client_and_rule(client):
    for _ in range(12):
        client.get("/v1/stations", headers=FREE)
    text = client.get("/metrics").text
    assert 'ratelimit_requests_total{client="student-timetable-bot",plan="free",outcome="allowed"} 10' in text
    assert 'ratelimit_requests_total{client="student-timetable-bot",plan="free",outcome="denied"} 2' in text
    assert 'ratelimit_denials_total{plan="free",rule="burst"} 2' in text


def test_two_app_instances_share_limits_through_sqlite(tmp_path, clock):
    """Simulates two worker processes behind a load balancer sharing one SQLite file."""
    settings = config.load()
    path = tmp_path / "limits.db"
    workers = [TestClient(create_app(settings, SQLiteStore(path), clock=clock)) for _ in range(2)]
    statuses = [workers[i % 2].get("/v1/stations", headers=FREE).status_code for i in range(12)]
    assert statuses.count(200) == 10

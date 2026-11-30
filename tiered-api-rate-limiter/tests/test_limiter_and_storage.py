import pytest

from api_rate_limiter import simulation
from api_rate_limiter.algorithms import build
from api_rate_limiter.config import Plan, Rule
from api_rate_limiter.limiter import RateLimiter
from api_rate_limiter.storage import MemoryStore, SQLiteStore

PLAN = Plan(
    "test",
    (
        Rule("burst", build("token_bucket", 5, 1)),
        Rule("minute", build("sliding_window_counter", 8, 60)),
    ),
)


@pytest.fixture(params=["memory", "sqlite"])
def store(request, tmp_path):
    return MemoryStore() if request.param == "memory" else SQLiteStore(tmp_path / "limits.db")


def test_request_must_pass_every_rule(store):
    limiter = RateLimiter(store)
    results = [limiter.check("app", PLAN, now=float(i), cost=1).allowed for i in range(10)]
    # The burst bucket refills every second, so the per-minute rule is what stops request 9.
    assert results == [True] * 8 + [False] * 2
    verdict = limiter.check("app", PLAN, now=10.0)
    assert verdict.binding.rule.name == "minute"
    assert verdict.retry_after > 0


def test_denied_request_consumes_from_no_rule(store):
    limiter = RateLimiter(store)
    for _ in range(5):
        assert limiter.check("app", PLAN, now=0.0).allowed
    assert not limiter.check("app", PLAN, now=0.0).allowed  # burst empty
    peek = limiter.peek("app", PLAN, now=0.0)
    by_rule = {r.rule.name: r.decision.remaining for r in peek.results}
    assert by_rule == {"burst": 0, "minute": 3}  # the denied request did not touch "minute"


def test_binding_rule_when_allowed_is_the_tightest(store):
    limiter = RateLimiter(store)
    verdict = limiter.check("app", PLAN, now=0.0, cost=3)
    assert verdict.allowed
    assert verdict.binding.rule.name == "burst"  # 2 left vs 5 left
    assert verdict.retry_after == 0


def test_clients_and_plans_are_isolated(store):
    limiter = RateLimiter(store)
    for _ in range(5):
        limiter.check("a", PLAN, now=0.0)
    assert not limiter.check("a", PLAN, now=0.0).allowed
    assert limiter.check("b", PLAN, now=0.0).allowed
    upgraded = Plan("upgraded", PLAN.rules)
    assert limiter.check("a", upgraded, now=0.0).allowed


def test_store_purges_expired_state(store):
    limiter = RateLimiter(store)
    limiter.check("a", PLAN, now=0.0)
    assert len(store) == 2
    assert store.purge(now=30.0) == 1  # the 1-second burst bucket has expired
    assert store.purge(now=1_000.0) == 1
    assert len(store) == 0


def test_sqlite_state_survives_reopening(tmp_path):
    path = tmp_path / "limits.db"
    for _ in range(5):
        RateLimiter(SQLiteStore(path)).check("app", PLAN, now=0.0)
    assert not RateLimiter(SQLiteStore(path)).check("app", PLAN, now=0.0).allowed


def test_sqlite_transaction_rolls_back_on_error(tmp_path):
    store = SQLiteStore(tmp_path / "limits.db")
    with pytest.raises(RuntimeError), store.transaction() as tx:
        tx.put("k", {"tat": 1.0}, 99.0)
        raise RuntimeError("boom")
    assert len(store) == 0


@pytest.mark.parametrize("kind", ["memory", "sqlite"])
def test_no_over_admission_under_thread_contention(kind, tmp_path):
    store = MemoryStore() if kind == "memory" else SQLiteStore(tmp_path / "c.db")
    assert simulation.contention(store, threads=8, requests_per_thread=25, limit=60) == 60


def test_contention_with_default_temporary_sqlite_store():
    assert simulation.contention(threads=4, requests_per_thread=10, limit=15) == 15


def test_boundary_burst_shows_fixed_window_weakness():
    times = simulation.boundary_burst(100, 60)
    results = {r.algorithm: r for r in simulation.compare(times, 100, 60)}
    assert results["fixed_window"].peak_in_window == 200
    assert results["sliding_window_log"].peak_in_window == 100
    assert results["sliding_window_counter"].peak_in_window <= 102
    assert results["sliding_window_log"].state_bytes > 10 * results["gcra"].state_bytes


def test_scraper_traffic_is_reproducible_and_log_is_exact():
    assert simulation.scraper_traffic(seed=1) == simulation.scraper_traffic(seed=1)
    results = {r.algorithm: r for r in simulation.compare(simulation.scraper_traffic(), 100, 60)}
    assert results["sliding_window_log"].peak_in_window == 100
    assert all(r.allowed + r.denied == 1015 for r in results.values())
    table = simulation.format_table(list(results.values()), 100)
    assert "fixed_window" in table and "+25" in table


def test_peak_in_window_uses_half_open_windows():
    assert simulation.peak_in_window([0.0, 1.0, 2.0], 1.0) == 1
    assert simulation.peak_in_window([0.0, 0.5, 0.9, 5.0], 1.0) == 3
    assert simulation.peak_in_window([], 1.0) == 0

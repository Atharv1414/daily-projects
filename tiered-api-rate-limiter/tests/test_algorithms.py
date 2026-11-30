import random

import pytest

from api_rate_limiter.algorithms import (
    ALGORITHMS,
    GCRA,
    FixedWindow,
    SlidingWindowCounter,
    SlidingWindowLog,
    TokenBucket,
    build,
)


def drive(algorithm, times, cost=1):
    """Feed requests through an algorithm, keeping state only when admitted."""
    state, decisions = None, []
    for t in times:
        decision, new_state = algorithm.evaluate(state, t, cost)
        if decision.allowed:
            state = new_state
        decisions.append(decision)
    return decisions, state


@pytest.mark.parametrize("name", sorted(ALGORITHMS))
def test_every_algorithm_admits_exactly_the_limit_at_one_instant(name):
    decisions, _ = drive(build(name, 5, 10), [100.0] * 8)
    assert [d.allowed for d in decisions] == [True] * 5 + [False] * 3
    assert [d.remaining for d in decisions[:5]] == [4, 3, 2, 1, 0]
    assert all(d.retry_after > 0 for d in decisions[5:])
    assert all(d.retry_after == 0 for d in decisions[:5])


@pytest.mark.parametrize("name", sorted(ALGORITHMS))
def test_retry_after_is_accurate_for_every_algorithm(name):
    """Waiting exactly retry_after (and no less) is enough for the next request to succeed."""
    algo = build(name, 4, 8)
    _, state = drive(algo, [10.0] * 4)
    denied, _ = algo.evaluate(state, 10.5, 1)
    assert not denied.allowed
    wait = denied.retry_after
    assert algo.evaluate(state, 10.5 + wait + 1e-5, 1)[0].allowed
    assert not algo.evaluate(state, 10.5 + wait - 0.05, 1)[0].allowed


@pytest.mark.parametrize("name", sorted(ALGORITHMS))
def test_zero_cost_peek_never_consumes(name):
    algo = build(name, 3, 1)
    _, state = drive(algo, [5.0])
    peek, after = algo.evaluate(state, 5.0, 0)
    assert peek.allowed and peek.remaining == 2
    assert algo.evaluate(after, 5.0, 2)[0].allowed


@pytest.mark.parametrize("name", sorted(ALGORITHMS))
def test_denied_requests_do_not_consume_allowance(name):
    algo = build(name, 3, 60)
    _, state = drive(algo, [0.0, 0.0, 0.0])
    _, denied_state = algo.evaluate(state, 1.0, 1)
    # Storing the denied state must not make the client wait any longer.
    assert algo.evaluate(denied_state, 1.0, 0)[0].remaining == algo.evaluate(state, 1.0, 0)[0].remaining


def test_fixed_window_resets_at_the_boundary_and_allows_a_double_burst():
    algo = FixedWindow(10, 60)
    decisions, _ = drive(algo, [59.5] * 10 + [60.0] * 10)
    assert all(d.allowed for d in decisions)  # 20 requests in half a second
    assert decisions[0].reset_after == pytest.approx(0.5)


def test_sliding_log_is_exact_over_any_window():
    algo = SlidingWindowLog(10, 60)
    decisions, _ = drive(algo, [59.5] * 10 + [60.0] * 10 + [119.6])
    assert sum(d.allowed for d in decisions[:20]) == 10
    assert decisions[-1].allowed  # the 59.5 entries have expired by 119.6


def test_sliding_counter_weights_the_previous_window():
    algo = SlidingWindowCounter(10, 60)
    _, state = drive(algo, [30.0] * 10)
    # 15 s into the next window, 75% of the previous 10 still count: 7.5 used, 2 whole left.
    decision, _ = algo.evaluate(state, 75.0, 0)
    assert decision.remaining == 2
    assert algo.evaluate(state, 75.0, 2)[0].allowed
    assert not algo.evaluate(state, 75.0, 3)[0].allowed


def test_sliding_counter_forgets_windows_older_than_one_window():
    algo = SlidingWindowCounter(10, 60)
    _, state = drive(algo, [30.0] * 10)
    assert algo.evaluate(state, 130.0, 10)[0].allowed


def test_token_bucket_refills_continuously_up_to_capacity():
    algo = TokenBucket(10, 10)  # 1 token per second
    _, state = drive(algo, [0.0] * 10)
    assert algo.evaluate(state, 3.0, 0)[0].remaining == 3
    assert algo.evaluate(state, 1_000.0, 0)[0].remaining == 10


def test_gcra_matches_token_bucket_on_random_traffic():
    rng = random.Random(7)
    times = sorted(rng.uniform(0, 120) for _ in range(600))
    costs = [rng.choice([1, 1, 1, 2, 5]) for _ in times]
    tb, gcra = TokenBucket(20, 10), GCRA(20, 10)
    tb_state = gcra_state = None
    for t, c in zip(times, costs, strict=True):
        a, tb_new = tb.evaluate(tb_state, t, c)
        b, gcra_new = gcra.evaluate(gcra_state, t, c)
        assert a.allowed == b.allowed
        assert a.remaining == b.remaining
        assert a.retry_after == pytest.approx(b.retry_after, abs=1e-6)
        if a.allowed:
            tb_state, gcra_state = tb_new, gcra_new


def test_weighted_cost_uses_allowance_faster():
    decisions, _ = drive(GCRA(10, 1), [0.0] * 3, cost=5)
    assert [d.allowed for d in decisions] == [True, True, False]


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"limit": 0, "window": 1}, "limit"),
        ({"limit": 1, "window": 0}, "window"),
    ],
)
def test_invalid_parameters_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        TokenBucket(**kwargs)


def test_cost_validation_and_unknown_algorithm():
    algo = FixedWindow(5, 1)
    with pytest.raises(ValueError, match="exceeds"):
        algo.evaluate(None, 0.0, 6)
    with pytest.raises(ValueError, match="negative"):
        algo.evaluate(None, 0.0, -1)
    with pytest.raises(ValueError, match="unknown algorithm"):
        build("leaky_sieve", 1, 1)
    assert repr(algo) == "FixedWindow(limit=5, window=1)"
